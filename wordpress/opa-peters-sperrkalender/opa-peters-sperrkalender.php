<?php
/**
 * Plugin Name: OPA PETERS – Sperrkalender-Verbindung
 * Description: Verbindet die native Buchungsverwaltung und die OPA PETERS Zentrale. Keine Änderung der nativen Einstellungen, Bestellungen oder Kontingente.
 * Version: 1.0.0
 * Requires PHP: 7.4
 */
if (!defined('ABSPATH')) { exit; }

final class OPSK_Verbindung {
    const BASIS = 'https://bestellung.opapeters.de/api/shop/';
    const OPTION = 'opbm_central_options';
    const STATUS = 'opsk_sync_status';
    const CRON = 'opsk_sync_wordpress_sperren';
    const ARTEN = array('', 'torte', 'praline', 'vitrine', 'tonne', 'sonstiges');
    const PRODUKTE = array('torte', 'praline', 'tonne', 'sonstiges');
    const VERSION = '1.0.0';

    public static function datum($wert) {
        if (!is_string($wert) || !preg_match('/^\d{4}-\d{2}-\d{2}$/D', $wert)) { return false; }
        $d = DateTimeImmutable::createFromFormat('!Y-m-d', $wert, wp_timezone());
        return $d && $d->format('Y-m-d') === $wert ? $d : false;
    }

    private static function fehler($code) {
        return new WP_Error($code, 'Die Terminprüfung ist kurzzeitig nicht erreichbar. Bitte versuche es in einem Moment erneut.');
    }

    public static function native_zeilen() {
        // Nur explizite WordPress-Sperrtage, nie API-Ergebnis, Saison, Buchungen oder Vorlauf.
        if (!class_exists('OPBM_Central_Booking')) { return self::fehler('native_fehlt'); }
        $s = OPBM_Central_Booking::settings();
        $rows = array();
        foreach (array('product_blocked' => self::PRODUKTE, 'device_blocked' => array('vitrine')) as $key => $arten) {
            if (!isset($s[$key]) || !is_string($s[$key])) { return self::fehler('native_format'); }
            foreach (preg_split('/\r\n|\r|\n/', $s[$key]) as $tag) {
                $tag = trim($tag);
                if ($tag === '') { continue; }
                if (!self::datum($tag)) { return self::fehler('native_datum'); }
                foreach ($arten as $art) { $rows[$tag . '|' . $art] = array('datum' => $tag, 'art' => $art); }
            }
        }
        ksort($rows, SORT_STRING);
        return count($rows) <= 5000 ? array_values($rows) : self::fehler('native_groesse');
    }

    public static function sync() {
        // Revision vor Lesen der Quelle: ein älterer paralleler Versuch darf neuere Daten nicht überschreiben.
        $revision = (int) floor(microtime(true) * 1000);
        $rows = self::native_zeilen();
        if (is_wp_error($rows)) { return self::sync_status(false, $rows->get_error_code()); }
        $secret = function_exists('op_uebergabe_geheimnis') ? op_uebergabe_geheimnis() : '';
        if (!is_string($secret) || $secret === '') { return self::sync_status(false, 'signatur_fehlt'); }
        $body = wp_json_encode(array('typ' => 'wordpress-sperrtage-v1', 'revision' => $revision, 'sperren' => $rows));
        if (!is_string($body) || strlen($body) > 262144) { return self::sync_status(false, 'abbild_format'); }
        $antwort = wp_remote_post(self::BASIS . 'wordpress-sperrtage', array(
            'timeout' => 4, 'redirection' => 0, 'sslverify' => true, 'limit_response_size' => 8192,
            'headers' => array('Content-Type' => 'application/json', 'X-OP-Sperrtage-Signatur' => hash_hmac('sha256', "op-sperrtage-v1\n" . $body, $secret)),
            'body' => $body,
        ));
        if (is_wp_error($antwort)) { return self::sync_status(false, 'verbindung'); }
        $status = (int) wp_remote_retrieve_response_code($antwort);
        $data = json_decode(wp_remote_retrieve_body($antwort), true);
        $ok = $status === 200 && is_array($data) && ($data['ok'] ?? false) === true && ($data['anzahl'] ?? -1) === count($rows);
        return self::sync_status($ok, $ok ? '' : 'antwort_' . $status);
    }

    private static function sync_status($ok, $code) {
        $alt = (array) get_option(self::STATUS, array());
        update_option(self::STATUS, array('ok' => $ok, 'zeit' => time(), 'letzter_erfolg' => $ok ? time() : (int) ($alt['letzter_erfolg'] ?? 0), 'code' => $code), false);
        return $ok;
    }

    public static function option_geaendert($name) {
        if ($name === self::OPTION) { self::sync(); }
    }

    public static function cron_intervall($schedules) {
        $schedules['opsk_fuenf_minuten'] = array('interval' => 300, 'display' => 'OPA PETERS alle fünf Minuten');
        return $schedules;
    }

    public static function cron_planen() {
        if (!wp_next_scheduled(self::CRON)) { wp_schedule_event(time() + 60, 'opsk_fuenf_minuten', self::CRON); }
    }

    public static function aktivieren() {
        // Nur aktivieren, wenn die Zentrale und die native Quelle tatsächlich erreichbar sind.
        $tag = (new DateTimeImmutable('today', wp_timezone()))->format('Y-m-d');
        if (is_wp_error(self::zentral_zeilen($tag, $tag, true)) || !self::sync()) {
            wp_die('Sperrkalender nicht aktiviert: Zentrale bzw. native Sperrliste konnte nicht sicher geprüft werden. Der bestehende Shop bleibt unverändert.');
        }
        self::cron_planen();
    }

    public static function deaktivieren() { wp_clear_scheduled_hook(self::CRON); }

    /**
     * Für die Anzeige kurz zwischenspeichern, für die letzte Bestellprüfung IMMER frisch.
     * Fehlende, unvollständige oder ungültige Antworten gelten niemals als "frei".
     */
    public static function zentral_zeilen($von, $bis, $frisch = false) {
        $start = self::datum($von); $ende = self::datum($bis);
        if (!$start || !$ende || $ende < $start || $start->diff($ende)->days > 729) { return self::fehler('bereich'); }
        $cache_key = 'opsk_v1_' . md5($von . '|' . $bis);
        if (!$frisch) {
            $cache = get_transient($cache_key);
            if (is_array($cache) && isset($cache['rows'])) { return $cache['rows']; }
        }
        $url = add_query_arg(array('von' => $von, 'bis' => $bis), self::BASIS . 'sperrtage');
        $antwort = wp_remote_get($url, array('timeout' => 4, 'redirection' => 0, 'sslverify' => true, 'limit_response_size' => 262144, 'headers' => array('Cache-Control' => 'no-cache')));
        if (is_wp_error($antwort) || (int) wp_remote_retrieve_response_code($antwort) !== 200) { return self::fehler('zentral_verbindung'); }
        $data = json_decode(wp_remote_retrieve_body($antwort), true);
        if (!is_array($data) || ($data['ok'] ?? false) !== true || ($data['version'] ?? 0) !== 1 ||
            ($data['von'] ?? '') !== $von || ($data['bis'] ?? '') !== $bis ||
            !isset($data['sperren']) || !is_array($data['sperren']) || count($data['sperren']) > 5000 || array_values($data['sperren']) !== $data['sperren']) { return self::fehler('zentral_format'); }
        $rows = array();
        foreach ($data['sperren'] as $z) {
            if (!is_array($z) || !isset($z['datum'], $z['art']) || !self::datum($z['datum']) ||
                $z['datum'] < $von || $z['datum'] > $bis || !in_array($z['art'], self::ARTEN, true)) { return self::fehler('zentral_eintrag'); }
            $rows[] = array('datum' => $z['datum'], 'art' => $z['art']);
        }
        if (!$frisch) { set_transient($cache_key, array('rows' => $rows), 30); }
        return $rows;
    }

    public static function gesperrt($rows, $datum, $arten) {
        foreach ($rows as $z) {
            if ($z['datum'] === $datum && ($z['art'] === '' || in_array($z['art'], $arten, true))) { return true; }
        }
        return false;
    }

    private static function bestimmung($tag, $arten, $rows, $device) {
        if (self::gesperrt($rows, $tag, $arten)) { return 'Abholtag gesperrt'; }
        if ($device) {
            $rueckgabe = self::datum($tag)->modify('+1 day')->format('Y-m-d');
            if (self::gesperrt($rows, $rueckgabe, $arten)) { return 'Rückgabetag gesperrt'; }
        }
        return '';
    }

    public static function entscheidung($tag, $arten, $device = false, $frisch = true) {
        $datum = self::datum($tag);
        if (!$datum) { return self::fehler('datum'); }
        $native = self::native_zeilen();
        if (is_wp_error($native)) { return $native; }
        $grund = self::bestimmung($tag, $arten, $native, $device);
        if ($grund !== '') { return $grund; }
        // Für Vitrinen ist der native Rückgabetag der Folgetag (11 Uhr); keine Änderung der Gerätebelegung.
        if ($frisch) {
            $bis = $device ? $datum->modify('+1 day')->format('Y-m-d') : $tag;
            $rows = self::zentral_zeilen($tag, $bis, true);
        } else {
            // Der bestehende Vitrinenkalender fragt jeden Tag einzeln ab: ein Monatsfenster teilen.
            $von = $datum->modify('first day of this month')->format('Y-m-d');
            $bis = $datum->modify('first day of next month')->format('Y-m-d');
            $rows = self::zentral_zeilen($von, $bis, false);
        }
        return is_wp_error($rows) ? $rows : self::bestimmung($tag, $arten, $rows, $device);
    }

    public static function produktarten() {
        $arten = array();
        if (!function_exists('WC') || !WC() || !WC()->cart) { return $arten; }
        foreach (WC()->cart->get_cart() as $row) {
            $id = absint($row['product_id'] ?? 0);
            if (!$id || get_post_meta($id, '_opr2_pickup_product', true) !== 'yes') { continue; }
            $treffer = false;
            foreach (array('eistorten'=>'torte', 'eispralinen'=>'praline', 'eistonnen'=>'tonne') as $slug => $art) {
                if (has_term($slug, 'product_cat', $id)) { $arten[$art] = $art; $treffer = true; }
            }
            if (!$treffer) { $arten['sonstiges'] = 'sonstiges'; }
        }
        return array_values($arten);
    }

    public static function checkout($data, $errors) {
        // Vor nativer Kontingentreservierung (Priorität 20), nie erst bei nachträglicher Bestellübergabe.
        $arten = self::produktarten();
        if (!$arten || $errors->has_errors()) { return; }
        $tag = isset($_POST['opr2_pickup_date']) && is_string($_POST['opr2_pickup_date']) ? sanitize_text_field(wp_unslash($_POST['opr2_pickup_date'])) : '';
        if (!self::datum($tag)) { return; } // bestehende native Pflichtfeldprüfung bleibt zuständig
        $resultat = self::entscheidung($tag, $arten, false, true);
        if (is_wp_error($resultat)) { $errors->add('opsk_verbindung', $resultat->get_error_message()); }
        elseif ($resultat !== '') { $errors->add('opsk_sperrtag', 'Dieser Abholtag ist gesperrt. Bitte wähle einen anderen Termin.'); }
    }

    public static function reservierung() {
        // Keine zusätzliche Netzwerkabfrage für ungültige oder fremde Formulare.
        if (empty($_POST['opr2_nonce']) || !is_string($_POST['opr2_nonce']) ||
            !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['opr2_nonce'])), 'opr2_submit') || !empty($_POST['company_url'])) { return; }
        $tag = isset($_POST['reservation_date']) && is_string($_POST['reservation_date']) ? sanitize_text_field(wp_unslash($_POST['reservation_date'])) : '';
        if (!self::datum($tag)) { return; }
        $resultat = self::entscheidung($tag, array('vitrine'), true, true);
        if (!is_wp_error($resultat) && $resultat === '') { return; }
        $text = is_wp_error($resultat) ? $resultat->get_error_message() : 'Abhol- oder Rückgabetag ist gesperrt. Bitte wähle einen anderen Termin.';
        $url = wp_get_referer() ?: home_url('/eisvitrinen/');
        wp_safe_redirect(add_query_arg('opr2_error', rawurlencode($text), remove_query_arg(array('opr2_error','opr2_success'), $url)));
        exit;
    }

    public static function vitrinen_rest($response, $handler, $request) {
        if ($request->get_route() !== '/opr2/v1/availability' || is_wp_error($response)) { return $response; }
        $r = rest_ensure_response($response);
        $data = $r->get_data();
        if (!is_array($data) || empty($data['available'])) { return $response; } // jede native Ablehnung bleibt bestehen
        $tag = $request->get_param('date');
        $resultat = self::entscheidung($tag, array('vitrine'), true, false);
        if (is_wp_error($resultat) || $resultat !== '') {
            $data['available'] = false; $data['remaining'] = 0;
            $data['message'] = is_wp_error($resultat) ? $resultat->get_error_message() : $resultat;
            $r->set_data($data);
            return $r;
        }
        return $response;
    }

    public static function monat($request) {
        $monat = $request->get_param('monat');
        $modus = $request->get_param('modus');
        if (!is_string($monat) || !preg_match('/^20\d{2}-(0[1-9]|1[0-2])$/D', $monat) || !in_array($modus, array('produkt','vitrine'), true)) {
            return new WP_Error('opsk_format', 'Ungültige Kalenderabfrage.', array('status'=>400));
        }
        $device = $modus === 'vitrine';
        $roh = $request->get_param('arten');
        $arten = $device ? array('vitrine') : (is_string($roh) ? explode(',', $roh) : array());
        if (!$arten || count($arten)>4 || (!$device && array_diff($arten, self::PRODUKTE))) {
            return new WP_Error('opsk_arten', 'Ungültige Produktgruppe.', array('status'=>400));
        }
        $anfang = self::datum($monat . '-01');
        $ende = $anfang->modify('first day of next month');
        $von = $anfang->format('Y-m-d'); $bis = $ende->format('Y-m-d');
        $native = self::native_zeilen();
        $rows = self::zentral_zeilen($von, $bis, false);
        if (is_wp_error($native) || is_wp_error($rows)) { return new WP_Error('opsk_verbindung', 'Terminprüfung vorübergehend nicht verfügbar.', array('status'=>503)); }
        $alle = array_merge($native, $rows); $gesperrt = array();
        for ($d = $anfang; $d < $ende; $d = $d->modify('+1 day')) {
            $tag = $d->format('Y-m-d');
            $grund = self::bestimmung($tag, $arten, $alle, $device);
            if ($grund !== '') { $gesperrt[$tag] = $grund; }
        }
        $antwort = new WP_REST_Response(array('ok'=>true,'monat'=>$monat,'gesperrt'=>(object)$gesperrt));
        $antwort->header('Cache-Control','no-store, max-age=0');
        return $antwort;
    }

    public static function rest() {
        register_rest_route('opsk/v1', '/monat', array('methods'=>'GET','permission_callback'=>'__return_true','callback'=>array(__CLASS__,'monat')));
    }

    public static function frontend() {
        $kasse = function_exists('is_checkout') && is_checkout() && !is_order_received_page();
        $id = get_queried_object_id();
        $vitrine = $id && has_shortcode((string)get_post_field('post_content',$id), 'opa_peters_reservierung');
        if (!$kasse && !$vitrine) { return; }
        $arten = $kasse ? self::produktarten() : array('vitrine');
        if (!$arten) { return; }
        wp_enqueue_script('opsk-kalender', plugins_url('kalender.js', __FILE__), array(), self::VERSION, true);
        wp_localize_script('opsk-kalender', 'OPSK_KALENDER', array('url'=>rest_url('opsk/v1/monat'), 'modus'=>$kasse?'produkt':'vitrine', 'arten'=>$arten));
        wp_enqueue_style('opsk-kalender', plugins_url('kalender.css', __FILE__), array(),self::VERSION);
    }

    public static function hinweis() {
        if (!current_user_can('manage_woocommerce')) { return; }
        $s=(array)get_option(self::STATUS,array());
        if (empty($s['ok']) || time()-(int)($s['letzter_erfolg']??0)>900) {
            echo '<div class="notice notice-warning"><p>OPA PETERS: Sperrkalender-Verbindung zur Zentrale prüfen. Das letzte bestätigte WordPress-Abbild bleibt dort erhalten; die native Sperrliste wurde nicht verändert.</p></div>';
        }
    }

    public static function init() {
        add_filter('cron_schedules', array(__CLASS__,'cron_intervall'));
        add_action('init', array(__CLASS__,'cron_planen'), 120);
        add_action(self::CRON, array(__CLASS__,'sync'));
        add_action('updated_option', array(__CLASS__,'option_geaendert'), 10, 1);
        add_action('added_option', array(__CLASS__,'option_geaendert'), 10, 1);
        add_action('deleted_option', array(__CLASS__,'option_geaendert'), 10, 1);
        add_action('woocommerce_after_checkout_validation', array(__CLASS__,'checkout'), 19, 2);
        add_action('admin_post_opr2_submit_reservation', array(__CLASS__,'reservierung'), 5);
        add_action('admin_post_nopriv_opr2_submit_reservation', array(__CLASS__,'reservierung'), 5);
        add_filter('rest_request_after_callbacks', array(__CLASS__,'vitrinen_rest'), 20, 3);
        add_action('rest_api_init', array(__CLASS__,'rest'));
        add_action('wp_enqueue_scripts', array(__CLASS__,'frontend'), 30);
        add_action('admin_notices', array(__CLASS__,'hinweis'));
    }
}

OPSK_Verbindung::init();
register_activation_hook(__FILE__, array('OPSK_Verbindung','aktivieren'));
register_deactivation_hook(__FILE__, array('OPSK_Verbindung','deaktivieren'));
