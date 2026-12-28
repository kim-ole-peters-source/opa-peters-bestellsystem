<?php
/**
 * Plugin Name: OPA PETERS – Probe Bestellübertragung (nur Testkopie)
 * Description: Prüfstand für die Bestellübertragung in echtem WordPress. Läuft nur auf der Testkopie, spricht nie mit der echten Zentrale und nimmt Sendungen selbst entgegen.
 * Version: 1.0.0
 * Requires PHP: 7.4
 * Author: OPA PETERS
 *
 * Aufbau: siehe werkzeuge/testkopie/README.md. Die Dateien snippet-144.php und snippet-152.php sind der Code der Webseite
 * mit ausgetauschtem Ziel; sie liegen nicht im Repository.
 */
if (!defined('ABSPATH')) { exit; }
if (basename(rtrim(ABSPATH, '/')) !== 'testkopie3' || $GLOBALS['wpdb']->prefix !== 'wpstg2_') { return; }

const TKP_ECHTE_ZENTRALE = 'bestellung.opapeters.de';

// Zweite Sperre neben „Testkopie-Schutz“: zuletzt entscheidend, gilt für jede Anfrage über WordPress.
add_filter('pre_http_request', function ($vorher, $args, $url) {
    if (stripos((string) $url, TKP_ECHTE_ZENTRALE) === false) { return $vorher; }
    update_option('tkp_gesperrt', 1 + (int) get_option('tkp_gesperrt', 0), false);
    return new WP_Error('tkp_gesperrt', 'Probe: echte Zentrale gesperrt');
}, PHP_INT_MAX, 3);

/** Eigener Schlüssel der Probe, nie der echte. */
function op_uebergabe_geheimnis() { return hash_hmac('sha256', 'tkp-probe', AUTH_KEY . AUTH_SALT); }

foreach (array('snippet-144.php', 'snippet-152.php') as $tkp_datei) {
    $tkp_pfad = __DIR__ . '/' . $tkp_datei;
    if (is_file($tkp_pfad) && stripos((string) file_get_contents($tkp_pfad), TKP_ECHTE_ZENTRALE) === false) { require_once $tkp_pfad; }
}

add_filter('http_request_args', function ($args, $url) {
    if (strpos((string) $url, home_url('/')) === 0 && function_exists('opk_secret')) {
        $args['headers'] = is_array($args['headers']) ? $args['headers'] : array();
        $args['headers']['X-OPK'] = opk_secret();       // lässt die Kopie eigene Anfragen ohne Anmeldung durch
    }
    return $args;
}, 10, 2);

// ---------------------------------------------------------------- nachgestellte Zentrale
add_action('rest_api_init', function () {
    register_rest_route('tkp/v1', '/api/webshop-bestellung', array(
        'methods' => 'POST', 'permission_callback' => '__return_true',
        'callback' => function ($anfrage) {
            $rumpf = $anfrage->get_body();
            if (!hash_equals(hash_hmac('sha256', $rumpf, op_uebergabe_geheimnis()), (string) $anfrage->get_header('x_op_signatur'))) {
                return new WP_REST_Response(array('ok' => false), 401);
            }
            wp_cache_delete('tkp_modus', 'options');
            if (get_option('tkp_modus', 'ok') !== 'ok') { return new WP_REST_Response(array('ok' => false), 503); }
            $liste = (array) get_option('tkp_empfangen', array());
            $liste[] = array('zeit' => gmdate('H:i:s'), 'wiederholung' => (string) $anfrage->get_header('x_opbu_wiederholung'), 'daten' => json_decode($rumpf, true));
            update_option('tkp_empfangen', $liste, false);
            return new WP_REST_Response(array('ok' => true, 'meldung' => 'Probe'), 200);
        },
    ));
});

// ---------------------------------------------------------------- Bedienung (nur Verwalter)
add_action('admin_menu', function () {
    add_management_page('Probe Bestellübertragung', 'Probe Bestellübertragung', 'manage_options', 'tkp', function () {
        echo '<div class="wrap"><h1>Probe Bestellübertragung</h1><p id="tkp" data-nonce="' . esc_attr(wp_create_nonce('tkp')) . '">Nur für die Testkopie.</p></div>';
    });
});

/** Unterschriebene Anfrage wie die Zentrale (bestellabgleich.py), über echtes HTTP an die Kopie. */
function tkp_abgleich($methode, $route, $param, $rumpf = '') {
    $zeit = (string) time();
    $nonce = bin2hex(random_bytes(16));
    $param['n'] = $nonce;
    ksort($param, SORT_STRING);
    $teile = array();
    foreach ($param as $k => $v) { $teile[] = $k . '=' . $v; }
    $text = implode("\n", array('op-abgleich-v1', $zeit, $nonce, $methode, $route, implode('&', $teile), hash('sha256', $rumpf)));
    $r = wp_remote_request(home_url('/wp-json/opa-peters/v1/abgleich/' . $route) . '?' . http_build_query($param), array(
        'method' => $methode, 'timeout' => 30, 'redirection' => 0, 'body' => $rumpf === '' ? null : $rumpf,
        'headers' => array('X-OP-Zeit' => $zeit, 'X-OP-Nonce' => $nonce, 'X-OP-Signatur' => hash_hmac('sha256', $text, op_uebergabe_geheimnis()), 'Content-Type' => 'application/json')));
    if (is_wp_error($r)) { return array('fehler' => $r->get_error_message()); }
    $inhalt = wp_remote_retrieve_body($r);
    $sig = hash_hmac('sha256', "op-abgleich-antwort-v1\n" . $nonce . "\n" . $inhalt, op_uebergabe_geheimnis());
    return array('code' => wp_remote_retrieve_response_code($r), 'unterschrift_gueltig' => hash_equals($sig, (string) wp_remote_retrieve_header($r, 'x-op-signatur')),
                 'antwort' => json_decode($inhalt, true) ?: substr($inhalt, 0, 300));
}

/** Vorgemerkte Läufe der Bestellübertragung sofort ausführen (WP-Cron ist auf der Kopie aus). */
function tkp_cron($haken) {
    $n = 0;
    foreach ((array) _get_cron_array() as $zeit => $ereignisse) {
        foreach (isset($ereignisse[$haken]) ? $ereignisse[$haken] : array() as $e) {
            if (empty($e['schedule'])) { wp_unschedule_event($zeit, $haken, $e['args']); }
            do_action_ref_array($haken, $e['args']);
            $n++;
        }
    }
    return $n;
}

add_action('wp_ajax_tkp', function () {
    check_ajax_referer('tkp');
    if (!current_user_can('manage_options')) { wp_die('', '', array('response' => 403)); }
    global $wpdb;
    $was = sanitize_key($_POST['was'] ?? '');
    $p = json_decode(wp_unslash($_POST['p'] ?? '{}'), true) ?: array();
    $aus = array();
    if ($was === 'sperre') {
        // nur die Filter fragen, nichts senden
        $f = apply_filters('pre_http_request', false, array('body' => '', 'headers' => array()), 'https://' . TKP_ECHTE_ZENTRALE . '/pruefung');
        $aus = array('sperre' => is_wp_error($f) ? $f->get_error_code() : 'OFFEN', 'ziel' => defined('OP_UEBERGABE_ZIEL') ? OP_UEBERGABE_ZIEL : null,
                     'snippet_152' => function_exists('op_res_uebergeben'), 'plugin' => class_exists('OPBU_Uebertragung') ? OPBU_Uebertragung::VERSION : null,
                     'geheimnis_ist_probe' => op_uebergabe_geheimnis() === hash_hmac('sha256', 'tkp-probe', AUTH_KEY . AUTH_SALT), 'cron_aus' => defined('DISABLE_WP_CRON') && DISABLE_WP_CRON);
    } elseif ($was === 'modus') {
        update_option('tkp_modus', ($p['modus'] ?? 'ok') === 'ok' ? 'ok' : 'aus', false);
    } elseif ($was === 'leeren') {
        delete_option('tkp_empfangen'); delete_option('tkp_gesperrt');
    } elseif ($was === 'cron') {
        $aus = array('gelaufen' => tkp_cron(sanitize_key($p['haken'])));
    } elseif ($was === 'verlieren') {       // Vormerkung geht verloren, wie bei gleichzeitigem WP-Cron
        $aus = array('entfernt' => wp_clear_scheduled_hook('op_res_uebergabe', array((int) $p['id'])));
    } elseif ($was === 'faellig') {
        $t = OPBU_Uebertragung::tabelle();
        $wpdb->query("UPDATE $t SET naechster_versuch='2000-01-01 00:00:00' WHERE status IN ('offen','abgelehnt')");
        delete_transient('opbu_laeuft');
    } elseif ($was === 'abgleich') {
        $aus = tkp_abgleich($p['methode'] ?? 'GET', sanitize_key($p['route']), (array) ($p['param'] ?? array()), (string) ($p['rumpf'] ?? ''));
    } elseif ($was === 'shop') {
        // künstliche Bestellung; Zahlungen und Mails sind auf der Kopie gesperrt
        $o = wc_create_order();
        $prod = wc_get_products(array('limit' => 1, 'status' => 'publish', 'orderby' => 'ID', 'order' => 'ASC'));
        if ($prod) { $o->add_product($prod[0], 1); }
        $o->set_billing_first_name('Probe'); $o->set_billing_last_name('Kundin'); $o->set_billing_email('probe@example.invalid');
        $o->update_meta_data($p['datumsfeld'] ?? 'opr2_pickup_date', $p['tag'] ?? '');
        $o->calculate_totals(); $o->save();
        if (!empty($p['kasse'])) { do_action('woocommerce_checkout_order_processed', $o->get_id(), array(), $o); }
        $aus = array('id' => $o->get_id());
    } elseif ($was === 'shopstatus') {
        $o = wc_get_order((int) $p['id']);
        $aus = array('ok' => $o ? $o->update_status(sanitize_key($p['status']), 'Probe') : false);
    } elseif ($was === 'alt') {
        // Vorgang künstlich älter machen (Nachbauen erst nach 15 Minuten)
        $id = (int) $p['id'];
        if ($o = (function_exists('wc_get_order') ? wc_get_order($id) : false)) { $o->set_date_created(time() - 7200); $o->save(); }
        else { $wpdb->update($wpdb->posts, array('post_date' => wp_date('Y-m-d H:i:s', time() - 7200), 'post_date_gmt' => gmdate('Y-m-d H:i:s', time() - 7200)), array('ID' => $id)); clean_post_cache($id); }
    } elseif ($was === 'vergessen') {
        $wpdb->delete(OPBU_Uebertragung::tabelle(), array('fremd_id' => (string) (int) $p['id']));
    } elseif ($was === 'res') {
        $m = array();
        foreach (get_post_meta((int) $p['id']) as $k => $v) { $m[$k] = maybe_unserialize($v[0]); }
        $aus = array('beitrag' => get_post((int) $p['id'], ARRAY_A), 'felder' => $m);
    }
    $cron = array();
    foreach ((array) _get_cron_array() as $zeit => $ereignisse) {
        foreach ($ereignisse as $h => $e) { if (preg_match('/^(op_|opbu_)/', $h)) { foreach ($e as $x) { $cron[] = array($h, $zeit - time(), $x['args']); } } }
    }
    $zeilen = class_exists('OPBU_Uebertragung') ? $wpdb->get_results('SELECT quelle, fremd_id, bestellnummer, bestellart, status, versuche, ergebnis, letzter_code, letzter_fehler FROM ' . OPBU_Uebertragung::tabelle() . ' ORDER BY id', ARRAY_A) : null;
    wp_send_json(array('ergebnis' => $aus, 'empfangen' => (array) get_option('tkp_empfangen', array()), 'gesperrt' => (int) get_option('tkp_gesperrt', 0),
                       'modus' => get_option('tkp_modus', 'ok'), 'ausgang' => $zeilen, 'cron' => $cron, 'dbfehler' => $wpdb->last_error));
});
