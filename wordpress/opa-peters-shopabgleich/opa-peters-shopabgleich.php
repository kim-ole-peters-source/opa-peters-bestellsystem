<?php
/**
 * Plugin Name: OPA PETERS – Shop-Abgleich mit der Zentrale
 * Description: Holt Produktangaben, Preise und Verkaufsregeln für Eistorten und Eispralinen aus der OPA PETERS Zentrale. Vergleicht zunächst nur; Änderungen an Produkten erst nach dem Einschalten. Legt keine Produkte an, löscht keine und berührt Vitrinen, Eistonnen und Bestellungen nicht.
 * Version: 0.1.3
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Ablauf: WordPress fragt (alle 15 Minuten oder auf Knopfdruck), die Zentrale antwortet. Anfrage und Antwort sind mit dem vorhandenen
 * gemeinsamen Schlüssel unterschrieben, die Antwort gilt nur für genau diese Anfrage. Die Zentrale kann nichts von sich aus ändern.
 * - Ausfall der Zentrale: Der zuletzt geholte Stand gilt weiter, der nächste Lauf versucht es erneut.
 * - Geändert werden nur zugeordnete Produkte (Produktnummer), die in der Zentrale zur Weitergabe freigegeben sind, und nur Abweichungen.
 * - Vor der ersten Änderung merkt sich das Plugin die bisherigen Werte; „Vorherige Werte zurückholen“ stellt sie wieder her.
 * - Saison: Außerhalb des Zeitraums wird ein Produkt ausgeblendet und ist nicht kaufbar. Am Produkt selbst ändert das nichts.
 */
require_once __DIR__ . '/regeln.php';

final class OPSA_Abgleich {
    const VERSION = '0.1.3';
    const CRON = 'opsa_abgleich';
    const TYP = 'shopregeln-v1';
    const REGELN = 'opsa_regeln';          // zuletzt geholter Stand
    const STAND = 'opsa_stand';            // zuletzt angewendete Revision und Fehler
    const SCHALTER = 'opsa_anwenden';      // '1' = Änderungen anwenden
    const VORHER = '_opsa_vorher';
    const PFAD = '/api/shop/wordpress-abgleich';

    public static function start() {
        add_filter('cron_schedules', array(__CLASS__, 'zeitplaene'));
        add_action(self::CRON, array(__CLASS__, 'lauf'));
        add_action('admin_menu', array(__CLASS__, 'menue'), 99);
        add_action('admin_post_opsa_tun', array(__CLASS__, 'admin_tun'));
        add_filter('woocommerce_is_purchasable', array(__CLASS__, 'kaufbar'), 99, 2);
        add_filter('woocommerce_variation_is_purchasable', array(__CLASS__, 'kaufbar'), 99, 2);
        add_filter('woocommerce_product_is_visible', array(__CLASS__, 'sichtbar'), 99, 2);
        add_filter('woocommerce_variation_is_visible', array(__CLASS__, 'groesse_sichtbar'), 99, 3);
        add_action('woocommerce_product_query', array(__CLASS__, 'liste_filtern'));
    }

    public static function aktivieren() {
        if (!wp_next_scheduled(self::CRON)) { wp_schedule_event(time() + 120, 'opsa_15min', self::CRON); }
    }

    public static function deaktivieren() { wp_clear_scheduled_hook(self::CRON); }

    public static function zeitplaene($plaene) {
        $plaene['opsa_15min'] = array('interval' => 900, 'display' => 'Alle 15 Minuten (Shop-Abgleich)');
        return $plaene;
    }

    // ------------------------------------------------------------------ Verbindung

    public static function geheimnis() {
        if (function_exists('op_uebergabe_geheimnis')) {
            $s = op_uebergabe_geheimnis();
            if (is_string($s) && $s !== '') { return $s; }
        }
        if (defined('OPA_PETERS_WEBSHOP_SECRET') && OPA_PETERS_WEBSHOP_SECRET) { return (string) OPA_PETERS_WEBSHOP_SECRET; }
        return (string) get_option('opbu_geheimnis', '');
    }

    public static function adresse() {
        return (defined('OPA_PETERS_ZENTRALE') ? rtrim((string) OPA_PETERS_ZENTRALE, '/') : 'https://bestellung.opapeters.de') . self::PFAD;
    }

    private static function cent($preis) {
        return ($preis === '' || $preis === null) ? null : (int) round(((float) $preis) * 100);
    }

    /** Produktliste für den Vergleich in der Zentrale: nur öffentliche Katalogangaben. */
    public static function katalog() {
        $liste = array();
        foreach (wc_get_products(array('limit' => 400, 'status' => array('publish', 'private', 'draft'), 'type' => array('simple', 'variable'), 'orderby' => 'ID', 'order' => 'ASC')) as $p) {
            $varianten = array();
            if ($p->is_type('variable')) {
                foreach ($p->get_children() as $id) {
                    $v = wc_get_product($id);
                    if ($v) { $varianten[] = array('wp_id' => (int) $id, 'name' => implode(', ', array_filter(array_map('strval', $v->get_attributes()))), 'status' => $v->get_status(), 'preis_cent' => self::cent($v->get_regular_price())); }
                }
            }
            $bild = $p->get_image_id() ? wp_get_attachment_url($p->get_image_id()) : '';
            $kategorien = array();
            foreach ($p->get_category_ids() as $k) { $t = get_term($k); if ($t && !is_wp_error($t)) { $kategorien[] = $t->name; } }
            $liste[] = array('wp_id' => (int) $p->get_id(), 'name' => $p->get_name(), 'status' => $p->get_status(), 'preis_cent' => $varianten ? null : self::cent($p->get_regular_price()),
                'beschreibung' => wp_strip_all_tags((string) $p->get_description()), 'bild_url' => (string) $bild, 'kategorien' => $kategorien, 'varianten' => $varianten);
        }
        return $liste;
    }

    /** Meldet den eigenen Stand und holt den aktuellen. -> true oder Fehlertext. */
    public static function holen() {
        $geheim = self::geheimnis();
        if ($geheim === '') { return 'Der gemeinsame Schlüssel fehlt.'; }
        $stand = self::stand();
        $nonce = bin2hex(random_bytes(16));
        $rumpf = wp_json_encode(array('typ' => self::TYP, 'zeit' => (int) floor(microtime(true) * 1000), 'nonce' => $nonce,
            'stand' => array('revision' => $stand['revision'], 'fehler' => $stand['fehler']), 'katalog' => self::katalog()));
        $a = wp_remote_post(self::adresse(), array('timeout' => 20, 'redirection' => 0, 'body' => $rumpf,
            'headers' => array('Content-Type' => 'application/json', 'X-OP-Regeln-Signatur' => hash_hmac('sha256', "op-shopregeln-v1\n" . $rumpf, $geheim))));
        if (is_wp_error($a)) { return 'Die Zentrale ist nicht erreichbar.'; }
        $code = (int) wp_remote_retrieve_response_code($a);
        if ($code !== 200) { return 'Die Zentrale hat nicht geantwortet wie erwartet (' . $code . ').'; }
        $inhalt = (string) wp_remote_retrieve_body($a);
        $sig = (string) wp_remote_retrieve_header($a, 'x-op-regeln-antwort');
        if (!hash_equals(hash_hmac('sha256', "op-shopregeln-antwort-v1\n" . $nonce . "\n" . $inhalt, $geheim), $sig)) { return 'Die Unterschrift der Antwort stimmt nicht.'; }
        $d = json_decode($inhalt, true);
        if (!is_array($d) || empty($d['ok']) || (int) (isset($d['version']) ? $d['version'] : 0) !== 1 || !isset($d['revision'], $d['regeln']['produkte']) || !is_array($d['regeln']['produkte'])) {
            return 'Die Antwort der Zentrale ist unvollständig.';
        }
        $alt = self::regeln();
        if ($alt && (int) $d['revision'] < (int) $alt['revision']) { return 'Die Zentrale meldet einen älteren Stand als den vorhandenen (nach einer Wiederherstellung?). Bitte prüfen.'; }
        update_option(self::REGELN, array('revision' => (int) $d['revision'], 'fingerabdruck' => (string) $d['fingerabdruck'], 'geholt' => time(), 'daten' => $d['regeln']), false);
        return true;
    }

    public static function regeln() {
        $r = get_option(self::REGELN, null);
        return is_array($r) && isset($r['daten']) ? $r : null;
    }

    public static function stand() {
        $s = get_option(self::STAND, null);
        return is_array($s) ? $s : array('revision' => 0, 'fehler' => array(), 'meldung' => '', 'zeit' => 0);
    }

    private static function stand_setzen($werte) { update_option(self::STAND, array_merge(self::stand(), $werte), false); }

    /** Ein Durchgang: holen, bei eingeschaltetem Schalter anwenden, Ergebnis zurückmelden. */
    public static function lauf() {
        if (get_transient('opsa_laeuft')) { return 'Es läuft schon ein Abgleich.'; }
        set_transient('opsa_laeuft', 1, 300);
        try {
            $ok = self::holen();
            if ($ok === true && self::eingeschaltet()) {
                $vorher = self::stand();
                $fehler = self::anwenden();
                $r = self::regeln();
                self::stand_setzen(array('revision' => $r['revision'], 'fehler' => $fehler));
                if ($vorher['revision'] !== $r['revision'] || $vorher['fehler'] !== $fehler) { $ok = self::holen(); }     // Ergebnis gleich melden
            }
        } finally {
            delete_transient('opsa_laeuft');
        }
        self::stand_setzen(array('meldung' => $ok === true ? '' : $ok, 'zeit' => time()));
        return $ok;
    }

    // ------------------------------------------------------------------ Anwenden

    public static function eingeschaltet() { return get_option(self::SCHALTER, '0') === '1'; }

    private static function preis($cent) { return number_format($cent / 100, 2, '.', ''); }

    /** Welche Werte würden sich ändern? -> array(array(Objekt, Feld, alt, neu)), Fehlertexte über $fehler. */
    public static function aenderungen($e, &$fehler) {
        $liste = array();
        $p = wc_get_product((int) $e['wp_id']);
        $melden = function ($text) use (&$fehler, $e) { $fehler[] = array('wp_id' => (int) $e['wp_id'], 'text' => $text); };
        if (!$p || $p->get_status() === 'trash' || !($p->is_type('simple') || $p->is_type('variable'))) { $melden('Dieses Produkt gibt es hier nicht.'); return $liste; }
        if (trim((string) $e['name']) !== '' && $p->get_name() !== $e['name']) { $liste[] = array($p, 'name', $p->get_name(), $e['name']); }
        $text = trim((string) $e['beschreibung']);
        $glatt = function ($t) { return trim(preg_replace('/\s+/u', ' ', wp_strip_all_tags((string) $t))); };
        if ($text !== '' && $glatt($p->get_description()) !== $glatt($text)) { $liste[] = array($p, 'description', $p->get_description(), $text); }
        $preise = array();
        if ($p->is_type('variable')) {
            $kinder = array_map('intval', $p->get_children());
            foreach ($e['varianten'] as $v) {
                if (!in_array((int) $v['wp_id'], $kinder, true)) { $melden('Die Größe „' . $v['name'] . '“ gehört nicht zu diesem Produkt.'); continue; }
                $preise[] = array(wc_get_product((int) $v['wp_id']), (int) $v['preis_cent'], $v['name']);
            }
            if (count($preise) < count($kinder)) { $melden('Nicht alle Größen sind in der Zentrale zugeordnet; deren Preise bleiben unverändert.'); }
        } else {
            $preise[] = array($p, (int) $e['preis_cent'], $p->get_name());
        }
        foreach ($preise as $x) {
            list($o, $cent, $name) = $x;
            if (!$o || self::cent($o->get_regular_price()) === $cent) { continue; }
            if ($cent <= 0) { $melden('Preis 0 für „' . $name . '“ wird nicht übernommen.'); continue; }
            if (!wc_prices_include_tax()) { $melden('Preise sind hier ohne Steuer eingestellt; der Preis wird nicht übernommen.'); continue; }
            if ((string) $o->get_sale_price() !== '') { $melden('Für „' . $name . '“ ist hier ein Angebotspreis gesetzt; der Preis bleibt unverändert.'); continue; }
            $liste[] = array($o, 'regular_price', (string) $o->get_regular_price(), self::preis($cent));
        }
        return $liste;
    }

    private static function schreiben($objekt, $feld, $wert) {
        if ($feld === 'name') { $objekt->set_name($wert); }
        elseif ($feld === 'description') { $objekt->set_description($wert); }
        elseif ($feld === 'regular_price') { $objekt->set_regular_price($wert); }
        elseif ($feld === 'bild_alt') { update_post_meta($objekt->get_image_id(), '_wp_attachment_image_alt', $wert); return; }
        $objekt->save();
    }

    /** Wendet den geholten Stand an. Ein Fehler bei einem Produkt hält die anderen nicht auf. -> Fehlerliste */
    public static function anwenden() {
        $fehler = array();
        $r = self::regeln();
        foreach ($r ? $r['daten']['produkte'] : array() as $e) {
            if (empty($e['uebernehmen'])) { continue; }
            try {
                $aenderungen = self::aenderungen($e, $fehler);
                $p = wc_get_product((int) $e['wp_id']);
                $alt = trim((string) (isset($e['bild_alt']) ? $e['bild_alt'] : ''));
                if ($p && $alt !== '' && $p->get_image_id() && get_post_meta($p->get_image_id(), '_wp_attachment_image_alt', true) !== $alt) {
                    $aenderungen[] = array($p, 'bild_alt', (string) get_post_meta($p->get_image_id(), '_wp_attachment_image_alt', true), $alt);
                }
                foreach ($aenderungen as $a) {
                    list($objekt, $feld, $bisher, $neu) = $a;
                    $id = $objekt->get_id();
                    $vorher = get_post_meta($id, self::VORHER, true);
                    $vorher = is_array($vorher) ? $vorher : array();
                    if (!array_key_exists($feld, $vorher)) { $vorher[$feld] = $bisher; update_post_meta($id, self::VORHER, wp_slash($vorher)); }     // immer der Wert vor dem Plugin
                    self::schreiben($objekt, $feld, $neu);
                }
                if ($aenderungen && function_exists('wc_delete_product_transients')) { wc_delete_product_transients((int) $e['wp_id']); }
            } catch (Throwable $f) {
                $fehler[] = array('wp_id' => (int) $e['wp_id'], 'text' => 'Speichern fehlgeschlagen (' . get_class($f) . ').');
            }
        }
        return $fehler;
    }

    /** Rückweg: schaltet das Anwenden aus und stellt alle Werte von vor dem Plugin wieder her. -> Anzahl der Felder */
    public static function zurueckholen() {
        update_option(self::SCHALTER, '0', false);
        $n = 0;
        foreach (get_posts(array('post_type' => array('product', 'product_variation'), 'post_status' => 'any', 'numberposts' => -1, 'fields' => 'ids', 'meta_key' => self::VORHER)) as $id) {
            $vorher = get_post_meta($id, self::VORHER, true);
            $o = wc_get_product($id);
            if (!$o || !is_array($vorher)) { continue; }
            foreach ($vorher as $feld => $wert) { self::schreiben($o, $feld, $wert); $n++; }
            delete_post_meta($id, self::VORHER);
        }
        self::stand_setzen(array('revision' => 0, 'fehler' => array()));
        return $n;
    }

    // ------------------------------------------------------------------ Saison und Freigabe

    private static function heute() { return (new DateTime('now', new DateTimeZone('Europe/Berlin')))->format('Y-m-d'); }

    /** Nummern der Produkte, die laut Zentrale heute nicht angeboten werden. */
    public static function ausgeblendet($heute = null) {
        $r = self::eingeschaltet() ? self::regeln() : null;
        $heute = $heute ? $heute : self::heute();
        $ids = array();
        foreach ($r ? $r['daten']['produkte'] : array() as $e) {
            if (empty($e['uebernehmen'])) { continue; }
            if (empty($e['sichtbar']) || ($e['sichtbar_von'] !== '' && $heute < $e['sichtbar_von']) || ($e['sichtbar_bis'] !== '' && $heute > $e['sichtbar_bis'])) { $ids[] = (int) $e['wp_id']; }
        }
        return $ids;
    }

    /** Nur einschränken, nie freigeben: Was WooCommerce für nicht kaufbar hält, bleibt es. */
    public static function kaufbar($ja, $produkt) {
        if (!$ja || !is_object($produkt)) { return $ja; }
        $id = $produkt->is_type('variation') ? $produkt->get_parent_id() : $produkt->get_id();
        return !in_array((int) $id, self::ausgeblendet(), true);
    }

    public static function sichtbar($ja, $id) { return $ja && !in_array((int) $id, self::ausgeblendet(), true); }

    /** Produktseite über einen alten Link: keine Größen anbieten, WooCommerce zeigt dann „nicht verfügbar“ statt eines Kaufknopfs. */
    public static function groesse_sichtbar($ja, $variante, $produkt) { return $ja && !in_array((int) $produkt, self::ausgeblendet(), true); }

    public static function liste_filtern($abfrage) {
        $ids = self::ausgeblendet();
        if ($ids) { $abfrage->set('post__not_in', array_merge((array) $abfrage->get('post__not_in'), $ids)); }
    }

    // ------------------------------------------------------------------ Verwaltung

    public static function menue() {
        add_submenu_page('woocommerce', 'Shop-Abgleich', 'Shop-Abgleich', 'manage_woocommerce', 'opsa', array(__CLASS__, 'seite'));
    }

    private static function knopf($tun, $text, $klasse = '') {
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '" style="display:inline-block;margin:0 8px 8px 0"><input type="hidden" name="action" value="opsa_tun"><input type="hidden" name="tun" value="' . esc_attr($tun) . '">';
        wp_nonce_field('opsa_tun');
        echo '<button class="button ' . esc_attr($klasse) . '">' . esc_html($text) . '</button></form>';
    }

    public static function seite() {
        if (!current_user_can('manage_woocommerce')) { return; }
        $r = self::regeln();
        $s = self::stand();
        $an = self::eingeschaltet();
        echo '<div class="wrap"><h1>Shop-Abgleich mit der Zentrale</h1>';
        echo '<p>' . ($an ? '<strong>Eingeschaltet:</strong> Freigegebene Produkte werden nach der Zentrale aktualisiert.' : '<strong>Nur Vergleich:</strong> An den Produkten wird nichts geändert.') . '</p>';
        if ($s['meldung'] !== '') { echo '<div class="notice notice-error inline"><p>' . esc_html($s['meldung']) . '</p></div>'; }
        echo '<p>Geholter Stand: ' . ($r ? (int) $r['revision'] . ' vom ' . esc_html(wp_date('d.m.Y, H:i', $r['geholt'])) . ' Uhr' : 'noch keiner') . '</p>';
        self::knopf('jetzt', 'Jetzt abgleichen', 'button-primary');
        self::knopf($an ? 'aus' : 'an', $an ? 'Nur noch vergleichen' : 'Änderungen anwenden');
        self::knopf('zurueck', 'Vorherige Werte zurückholen');
        $fehler = array();
        echo '<table class="widefat striped"><thead><tr><th>Produkt</th><th>Feld</th><th>Hier</th><th>Zentrale</th></tr></thead><tbody>';
        $namen = array('name' => 'Name', 'description' => 'Beschreibung', 'regular_price' => 'Preis');
        foreach ($r ? $r['daten']['produkte'] : array() as $e) {
            foreach (self::aenderungen($e, $fehler) as $a) {
                echo '<tr><td>' . esc_html($a[0]->get_name()) . (empty($e['uebernehmen']) ? ' (nicht freigegeben)' : '') . '</td><td>' . esc_html($namen[$a[1]]) . '</td><td>' . esc_html(wp_strip_all_tags($a[2])) . '</td><td>' . esc_html($a[3]) . '</td></tr>';
            }
        }
        foreach ($fehler as $f) { echo '<tr><td colspan="4">Produkt ' . (int) $f['wp_id'] . ': ' . esc_html($f['text']) . '</td></tr>'; }
        echo '</tbody></table></div>';
    }

    public static function admin_tun() {
        if (!current_user_can('manage_woocommerce')) { wp_die('Keine Berechtigung.'); }
        check_admin_referer('opsa_tun');
        $tun = isset($_POST['tun']) ? sanitize_key($_POST['tun']) : '';
        if ($tun === 'an' || $tun === 'aus') { update_option(self::SCHALTER, $tun === 'an' ? '1' : '0', false); }
        if ($tun === 'zurueck') { self::zurueckholen(); }
        if ($tun === 'jetzt' || $tun === 'an') { self::lauf(); }
        wp_safe_redirect(admin_url('admin.php?page=opsa'));
        exit;
    }
}

register_activation_hook(__FILE__, array('OPSA_Abgleich', 'aktivieren'));
register_deactivation_hook(__FILE__, array('OPSA_Abgleich', 'deaktivieren'));
OPSA_Abgleich::start();
