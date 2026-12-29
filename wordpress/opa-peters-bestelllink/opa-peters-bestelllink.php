<?php
/**
 * Plugin Name: OPA PETERS – Bestelllink
 * Description: Persönlicher Link in der Bestellmail: Stand der eigenen Bestellung ansehen und Produkte erneut in den Warenkorb legen. Ohne Kundenkonto. Ab Werk ausgeschaltet. Verschickt selbst keine Mails.
 * Version: 0.1.1
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Der Link enthält einen Schlüssel, der aus dem geheimen Schlüssel dieser WordPress-Installation berechnet wird. Er steht nirgends in der Datenbank
 * und lässt sich nicht aus der Bestellnummer ableiten. Beim ersten Öffnen wandert er in ein Cookie, die Adresse danach ist neutral.
 * Die Seite zeigt nur Artikel, Abholung, Stand und Summe, keine Angaben zur Person. Sie ändert die Bestellung nie.
 * Den aktuellen Stand holt der Webserver signiert aus der Zentrale; antwortet sie nicht, steht das auf der Seite.
 */
final class OPB_Bestelllink {
    const VERSION = '0.1.1';
    const MODUS = 'opb_modus';                 // aus | ein
    const FASSUNG = '_opb_fassung';            // zählt beim Erneuern hoch; 'gesperrt' = kein Link
    const FELD = 'opa-bestellung';
    const COOKIE = 'opa_bestellung';
    const TAGE_GUELTIG = 90;                   // nach dem Abholtag, ohne Abholtag nach der Bestellung
    const PFAD = '/api/shop/wordpress-bestellstand';
    const MAILS = array('customer_on_hold_order', 'customer_processing_order', 'customer_completed_order');
    const KATEGORIEN = array('eistorten', 'eispralinen');

    public static function start() {
        add_action('admin_menu', array(__CLASS__, 'menue'), 99);
        add_action('admin_post_opb_speichern', array(__CLASS__, 'speichern'));
        if (get_option(self::MODUS, 'aus') !== 'ein') { return; }
        add_action('woocommerce_email_after_order_table', array(__CLASS__, 'in_mail'), 5, 4);
        add_action('template_redirect', array(__CLASS__, 'eingang'), 0);
        add_filter('woocommerce_order_actions', array(__CLASS__, 'aktionen'));
        add_action('woocommerce_admin_order_data_after_billing_address', array(__CLASS__, 'beim_auftrag'));
        add_action('woocommerce_order_action_opb_neu', array(__CLASS__, 'erneuern'));
        add_action('woocommerce_order_action_opb_sperren', array(__CLASS__, 'sperren'));
    }

    // ------------------------------------------------------------------ Schlüssel

    private static function schluessel($bestellung) {
        $f = (string) $bestellung->get_meta(self::FASSUNG);
        return $f === 'gesperrt' ? '' : hash_hmac('sha256', 'opb-v1|' . $bestellung->get_id() . '|' . $bestellung->get_order_key() . '|' . (int) $f, wp_salt('auth'));
    }

    public static function link($bestellung) {
        $s = self::schluessel($bestellung);
        return $s === '' ? '' : add_query_arg(self::FELD, $bestellung->get_id() . '-' . $s, home_url('/'));
    }

    /** -> Bestellung oder null. Falsch, gesperrt, abgelaufen und unbekannt sind von außen nicht zu unterscheiden. */
    public static function oeffnen($wert) {
        if (!is_string($wert) || !preg_match('/^(\d{1,12})-([0-9a-f]{64})$/', $wert, $m)) { return null; }
        $b = wc_get_order((int) $m[1]);
        if (!$b || !is_a($b, 'WC_Order')) { return null; }
        $s = self::schluessel($b);
        if ($s === '' || !hash_equals($s, $m[2])) { return null; }
        $tag = (string) $b->get_meta('_opr2_pickup_date');
        $erstellt = $b->get_date_created();
        $ab = preg_match('/^\d{4}-\d\d-\d\d$/', $tag) ? strtotime($tag . ' 00:00:00 UTC') : ($erstellt ? $erstellt->getTimestamp() : 0);
        return time() > $ab + (self::TAGE_GUELTIG + 1) * 86400 ? null : $b;
    }

    public static function erneuern($b) { $b->update_meta_data(self::FASSUNG, (string) ((int) $b->get_meta(self::FASSUNG) + 1 + ($b->get_meta(self::FASSUNG) === 'gesperrt' ? time() : 0))); $b->save(); $b->add_order_note('Bestelllink erneuert. Der alte Link gilt nicht mehr.'); }

    public static function sperren($b) { $b->update_meta_data(self::FASSUNG, 'gesperrt'); $b->save(); $b->add_order_note('Bestelllink gesperrt.'); }

    public static function aktionen($a) { return $a + array('opb_neu' => 'Bestelllink erneuern (alter Link gilt nicht mehr)', 'opb_sperren' => 'Bestelllink sperren'); }

    /** Für Mitarbeitende: der aktuelle Link zum Weitergeben an genau diese Kundschaft. */
    public static function beim_auftrag($b) {
        $l = self::link($b);
        echo '<p><strong>Bestelllink:</strong><br>' . ($l === '' ? 'gesperrt' : '<input type="text" readonly style="width:100%" value="' . esc_attr($l) . '">') . '</p>';
    }

    /** Ergänzt nur vorhandene Kundenmails. Es entsteht keine zusätzliche Mail. */
    public static function in_mail($bestellung, $an_betrieb, $nur_text, $mail = null) {
        if ($an_betrieb || !$mail || !in_array($mail->id, self::MAILS, true)) { return; }
        $l = self::link($bestellung);
        if ($l === '') { return; }
        if ($nur_text) { echo "\nMeine Bestellung ansehen: " . esc_url_raw($l) . "\n"; return; }
        echo '<p style="margin:24px 0"><a href="' . esc_url($l) . '" style="display:inline-block;padding:14px 28px;border-radius:8px;background:#645d52;color:#ffffff;font-weight:bold;text-decoration:none">Meine Bestellung ansehen</a></p>'
            . '<p style="color:#5f594f">Der Link gehört nur zu dieser Bestellung. Bitte gib ihn nicht weiter.</p>';
    }

    // ------------------------------------------------------------------ Aufruf

    private static function cookie($wert) {
        setcookie(self::COOKIE, $wert, array('expires' => $wert === '' ? 1 : 0, 'path' => '/', 'secure' => is_ssl(), 'httponly' => true, 'samesite' => 'Lax'));
    }

    private static function weiter() { wp_safe_redirect(add_query_arg(self::FELD, 'ansehen', home_url('/')), 303); exit; }

    public static function eingang() {
        if (!isset($_GET[self::FELD])) { return; }
        if (!defined('DONOTCACHEPAGE')) { define('DONOTCACHEPAGE', true); }
        nocache_headers();
        header('Cache-Control: no-store, private');
        header('Referrer-Policy: no-referrer');
        header('X-Robots-Tag: noindex, nofollow');
        header("Content-Security-Policy: default-src 'none'; img-src 'self' https://opapeters.de https://www.opapeters.de; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'");
        $wert = is_string($_GET[self::FELD]) ? $_GET[self::FELD] : '';
        if ($wert !== 'ansehen') {
            $b = self::oeffnen($wert);
            self::cookie($b ? $wert : '');
            self::weiter();
        }
        $cookie = isset($_COOKIE[self::COOKIE]) ? $_COOKIE[self::COOKIE] : '';
        $b = self::oeffnen($cookie);
        if (!$b) { self::huelle('Bestellung nicht gefunden', '<p>Dieser Link ist ungültig oder abgelaufen. Bitte öffne den Link aus deiner Bestellmail noch einmal oder melde dich bei uns.</p>' . self::kontakt(null), 404); }
        if ($_SERVER['REQUEST_METHOD'] === 'POST') {
            $marke = isset($_POST['marke']) && is_string($_POST['marke']) ? $_POST['marke'] : '';
            if (hash_equals(self::marke($cookie), $marke)) { self::erneut_bestellen($b, isset($_POST['position']) && is_string($_POST['position']) ? $_POST['position'] : ''); }
            self::weiter();
        }
        self::seite($b, $cookie);
    }

    /** Formularmarke: Nur wer den Link hat, kann den Knopf auslösen. */
    private static function marke($cookie) { return hash_hmac('sha256', 'opb-formular|' . $cookie, wp_salt('nonce')); }

    // ------------------------------------------------------------------ Stand aus der Zentrale

    private static function geheimnis() {
        if (function_exists('op_uebergabe_geheimnis')) { $s = op_uebergabe_geheimnis(); if (is_string($s) && $s !== '') { return $s; } }
        if (defined('OPA_PETERS_WEBSHOP_SECRET') && OPA_PETERS_WEBSHOP_SECRET) { return (string) OPA_PETERS_WEBSHOP_SECRET; }
        return (string) get_option('opbu_geheimnis', '');
    }

    /** -> Antwort der Zentrale oder null. Eine Minute gemerkt, damit wiederholtes Neuladen die Zentrale nicht belastet. */
    public static function stand($b) {
        $merker = 'opb_stand_' . $b->get_id();
        $d = get_transient($merker);
        if (is_array($d)) { return isset($d['gefunden']) ? $d : null; }
        $d = self::stand_holen($b);
        set_transient($merker, $d ?: array(), 60);
        return $d;
    }

    private static function stand_holen($b) {
        $geheim = self::geheimnis();
        if ($geheim === '') { return null; }
        $nonce = bin2hex(random_bytes(16));
        $rumpf = wp_json_encode(array('typ' => 'bestellstand-v1', 'zeit' => (int) floor(microtime(true) * 1000), 'nonce' => $nonce, 'id' => (int) $b->get_id(), 'bestellnummer' => (string) $b->get_order_number()));
        $a = wp_remote_post((defined('OPA_PETERS_ZENTRALE') ? rtrim((string) OPA_PETERS_ZENTRALE, '/') : 'https://bestellung.opapeters.de') . self::PFAD, array('timeout' => 5, 'redirection' => 0, 'body' => $rumpf,
            'headers' => array('Content-Type' => 'application/json', 'X-OP-Bestellstand-Signatur' => hash_hmac('sha256', "op-bestellstand-v1\n" . $rumpf, $geheim))));
        if (is_wp_error($a) || (int) wp_remote_retrieve_response_code($a) !== 200) { return null; }
        $inhalt = (string) wp_remote_retrieve_body($a);
        if (!hash_equals(hash_hmac('sha256', "op-bestellstand-antwort-v1\n" . $nonce . "\n" . $inhalt, $geheim), (string) wp_remote_retrieve_header($a, 'x-op-bestellstand-antwort'))) { return null; }
        $d = json_decode($inhalt, true);
        return is_array($d) && !empty($d['ok']) && !empty($d['gefunden']) && isset($d['posten']) && is_array($d['posten']) ? $d : null;
    }

    /** -> array(Text, Klasse, abgeschlossen) */
    private static function lage($b, $z) {
        if (in_array($b->get_status(), array('cancelled', 'refunded', 'failed'), true) || ($z && $z['status'] === 'storniert')) { return array('Storniert', 'rot', false); }
        if ($z && $z['status'] === 'abgeholt') { return array('Abgeholt', 'gruen', true); }
        if (($z && $z['status'] === 'erledigt') || $b->get_status() === 'completed') { return array('Abgeschlossen', 'gruen', true); }
        return $b->get_status() === 'pending' ? array('Eingegangen', 'grau', false) : array('Bestätigt', 'gruen', false);
    }

    // ------------------------------------------------------------------ Erneut bestellen

    /** Kaufbares Produkt zu einer alten Position oder null. Nur Eistorten und Eispralinen, nur genau diese Größe. */
    private static function produkt($position) {
        $pid = (int) $position->get_product_id();
        $vid = (int) $position->get_variation_id();
        if (!$pid || !has_term(self::KATEGORIEN, 'product_cat', $pid)) { return null; }
        $p = wc_get_product($pid);
        $o = $vid ? wc_get_product($vid) : $p;
        if (!$p || !$o || $p->get_status() !== 'publish' || !$p->is_purchasable() || !$o->is_purchasable() || !$o->is_in_stock()) { return null; }
        if ($vid ? !$o->is_type('variation') || (int) $o->get_parent_id() !== $pid || in_array('', array_map('strval', $o->get_variation_attributes()), true) : !$p->is_type('simple')) { return null; }
        return $o;
    }

    private static function geeignet($position) { return (int) $position->get_product_id() && has_term(self::KATEGORIEN, 'product_cat', (int) $position->get_product_id()); }

    /** Legt mit aktuellen Preisen und ohne alten Termin in den Warenkorb. Der vorhandene Warenkorb bleibt, die alte Bestellung wird nur gelesen. */
    private static function erneut_bestellen($b, $wahl) {
        list(, , $fertig) = self::lage($b, self::stand($b));
        if (!$fertig || !WC()->cart || !WC()->session) { return; }
        $gut = $schlecht = array();
        foreach ($b->get_items() as $id => $pos) {
            if (($wahl !== 'alle' && $wahl !== (string) $id) || !self::geeignet($pos)) { continue; }
            $o = self::produkt($pos);
            $menge = max(1, (int) $pos->get_quantity());
            $ok = false;
            if ($o) { try { $ok = WC()->cart->add_to_cart((int) $pos->get_product_id(), $menge, (int) $pos->get_variation_id(), $pos->get_variation_id() ? $o->get_variation_attributes() : array()); } catch (Exception $e) { $ok = false; } }
            if ($ok) {
                $c = WC()->cart->get_cart();
                $gut[] = $menge . ' × ' . $pos->get_name() . (isset($c[$ok]) && $c[$ok]['quantity'] > $menge ? ' (jetzt ' . $c[$ok]['quantity'] . ' im Warenkorb)' : '');
            } else { $schlecht[] = $pos->get_name(); }
        }
        if (function_exists('wc_clear_notices')) { wc_clear_notices(); }                    // Grund steht unten auf dieser Seite
        WC()->session->set_customer_session_cookie(true);
        WC()->session->set('opb_meldung', array('gut' => $gut, 'schlecht' => $schlecht));
    }

    // ------------------------------------------------------------------ Seite

    private static function datum($tag) { return preg_match('/^(\d{4})-(\d\d)-(\d\d)$/', (string) $tag, $m) ? $m[3] . '.' . $m[2] . '.' . $m[1] : ''; }

    private static function menge($n) { return str_replace('.', ',', (string) (float) $n); }

    private static function kontakt($b) {
        $mail = sanitize_email((string) get_option('woocommerce_email_from_address', ''));
        return $mail === '' ? '' : '<p><a class="k zweit" href="mailto:' . esc_attr($mail) . ($b ? '?subject=' . rawurlencode('Bestellung ' . $b->get_order_number()) : '') . '">Bei Änderungswünschen Kontakt aufnehmen</a></p>';
    }

    private static function knopf($marke, $position, $text, $klasse, $wofuer = '') {
        return '<form method="post" action="' . esc_url(add_query_arg(self::FELD, 'ansehen', home_url('/'))) . '"><input type="hidden" name="marke" value="' . esc_attr($marke) . '"><button class="k ' . $klasse . '" name="position" value="' . esc_attr($position) . '"'
            . ($wofuer !== '' ? ' aria-label="' . esc_attr($wofuer . ' erneut bestellen') . '"' : '') . '>' . esc_html($text) . '</button></form>';
    }

    private static function seite($b, $cookie) {
        $z = self::stand($b);
        list($text, $farbe, $fertig) = self::lage($b, $z);
        $tag = self::datum($z ? $z['abholdatum'] : $b->get_meta('_opr2_pickup_date'));
        $zeit = $z ? (string) $z['abholzeit'] : '';
        $ort = $z && $z['standort'] !== '' ? $z['standort'] : (string) $b->get_meta('_opr2_pickup_location');
        $summe = $z ? $z['summe_cent'] / 100 : (float) $b->get_total();
        $h = '<p class="nr">Bestellung ' . esc_html($b->get_order_number()) . ' <span class="stand ' . $farbe . '">' . esc_html($text) . '</span></p>';
        if (!$z) { $h .= '<p class="hinweis">Der aktuelle Stand ist gerade nicht abrufbar. Du siehst deine Bestellung so, wie sie bei uns eingegangen ist.</p>'; }
        $m = WC()->session ? WC()->session->get('opb_meldung') : null;
        if (is_array($m)) {
            WC()->session->set('opb_meldung', null);
            if ($m['gut']) { $h .= '<div class="gut" role="status"><p><strong>Im Warenkorb:</strong> ' . esc_html(implode(', ', $m['gut'])) . '. Es gelten die aktuellen Preise. Den Abholtag wählst du neu.</p><p><a class="k" href="' . esc_url(wc_get_cart_url()) . '">Zum Warenkorb</a></p></div>'; }
            if ($m['schlecht']) { $h .= '<p class="hinweis" role="alert">Zurzeit nicht bestellbar: ' . esc_html(implode(', ', $m['schlecht'])) . '.</p>'; }
        }
        $h .= '<section class="kasten"><h2>' . ($tag ? 'Abholung am ' . $tag : 'Abholung') . ($zeit !== '' ? ', ' . esc_html($zeit) : '') . '</h2>' . ($ort !== '' ? '<p class="leise">' . esc_html($ort) . '</p>' : '') . '<ul>';
        if ($z) { foreach ($z['posten'] as $p) { $h .= '<li>' . esc_html(self::menge($p['menge']) . ' × ' . $p['produkt'] . ($p['variante'] !== '' && strpos($p['produkt'], $p['variante']) === false ? ', ' . $p['variante'] : '')) . (!empty($p['abholdatum']) && self::datum($p['abholdatum']) ? ' <span class="leise">Abholung ' . self::datum($p['abholdatum']) . '</span>' : '') . '</li>'; } }
        else { foreach ($b->get_items() as $p) { $h .= '<li>' . esc_html($p->get_quantity() . ' × ' . wp_strip_all_tags($p->get_name())) . (self::datum($p->get_meta('_opw_tag')) ? ' <span class="leise">Abholung ' . self::datum($p->get_meta('_opw_tag')) . '</span>' : '') . '</li>'; } }
        $h .= '</ul></section><section class="kasten summe"><span>Zahlung bei Abholung</span><strong>' . esc_html(number_format($summe, 2, ',', '.')) . ' €</strong></section>' . self::kontakt($b);
        $liste = '';
        $n = 0;
        foreach ($fertig ? $b->get_items() : array() as $id => $pos) {
            if (!self::geeignet($pos)) { continue; }
            $o = self::produkt($pos);
            $n += $o ? 1 : 0;
            $bild = $o && $o->get_image_id() ? (string) wp_get_attachment_image_url($o->get_image_id(), 'woocommerce_thumbnail') : '';
            $name = wp_strip_all_tags($pos->get_name());
            $liste .= '<li class="artikel">' . ($bild !== '' ? '<img src="' . esc_url($bild) . '" alt="" width="80" height="80">' : '<span class="bild"></span>') . '<span><strong>' . esc_html($name) . '</strong><br><span class="leise">' . (int) $pos->get_quantity() . ' Stück</span></span>'
                . ($o ? self::knopf(self::marke($cookie), (string) $id, 'Erneut bestellen', 'zweit', $name) : '<span class="leise">Zurzeit nicht bestellbar</span>') . '</li>';
        }
        if ($liste !== '') {
            $h .= '<section class="nochmal"><h2>Noch einmal bestellen</h2><p class="leise">Es entsteht eine neue Bestellung mit aktuellen Preisen und neuem Abholtag. Diese Bestellung bleibt unverändert.</p><ul class="kasten">' . $liste . '</ul>'
                . ($n > 1 ? self::knopf(self::marke($cookie), 'alle', 'Alle verfügbaren Produkte erneut bestellen', '') : '') . '</section>';
        }
        self::huelle('Deine Bestellung', $h, 200);
    }

    /** Eigene schlichte Seite ohne Theme, Skripte und Statistik: So sieht kein fremder Dienst den Aufruf. */
    private static function huelle($titel, $inhalt, $status) {
        status_header($status);
        header('Content-Type: text/html; charset=utf-8');
        $css = 'body{margin:0;background:#faf9f7;color:#211f1c;font:17px/1.5 Inter,system-ui,sans-serif}main{max-width:720px;margin:0 auto;padding:24px 20px 48px}.marke{display:block;padding:18px 20px;text-align:center;background:#fff;border-bottom:1px solid #ddd8d1;color:#645d52;font-weight:700;letter-spacing:.08em;text-decoration:none}'
            . 'h1{margin:0 0 4px;font-size:2rem}h2{margin:0 0 6px;font-size:1.2rem}.nr{font-size:1.1rem;font-weight:600}.stand{display:inline-block;margin-left:8px;padding:3px 14px;border-radius:99px;font-size:.95rem;background:#eeeae5}.stand.gruen{background:#e7eee7;color:#2f6148}.stand.rot{background:#fbeae7;color:#8c2415}'
            . '.kasten{margin:16px 0;padding:18px 20px;border:1px solid #ddd8d1;border-radius:12px;background:#fff}ul{margin:0;padding:0;list-style:none}li{padding:6px 0;overflow-wrap:anywhere}.leise{color:#5f594f}.summe{display:flex;justify-content:space-between;background:#f3eeea}.summe strong{font-size:1.2rem}'
            . '.hinweis,.gut{margin:16px 0;padding:14px 18px;border-radius:10px;background:#f7efdc}.gut{background:#e7eee7;color:#24503a}.gut p{margin:0 0 10px}.k{display:block;box-sizing:border-box;width:100%;min-height:48px;padding:12px 20px;border:1px solid #645d52;border-radius:8px;background:#645d52;color:#fff;font:inherit;font-weight:700;text-align:center;text-decoration:none;cursor:pointer}'
            . '.k.zweit{background:#fff;color:#645d52}:focus-visible{outline:3px solid #1f5fa8;outline-offset:2px}.nochmal{margin-top:40px}.artikel{display:grid;grid-template-columns:80px 1fr 200px;gap:16px;align-items:center;padding:14px 0}.artikel+.artikel{border-top:1px solid #ddd8d1}.artikel img,.bild{width:80px;height:80px;border-radius:8px;object-fit:cover;background:#f3eeea}'
            . '@media(max-width:600px){.artikel{grid-template-columns:64px 1fr}.artikel img,.bild{width:64px;height:64px}.artikel form,.artikel>.leise{grid-column:1/-1}}';
        echo '<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex,nofollow"><title>' . esc_html($titel) . ' – OPA PETERS</title><style>' . $css . '</style></head><body><a class="marke" href="' . esc_url(home_url('/')) . '">OPA PETERS</a><main><h1>' . esc_html($titel) . '</h1>' . $inhalt . '</main></body></html>';
        if (WC()->session) { WC()->session->save_data(); }
        exit;
    }

    // ------------------------------------------------------------------ Verwaltung

    public static function menue() { add_submenu_page('woocommerce', 'Bestelllink', 'Bestelllink', 'manage_woocommerce', 'opb', array(__CLASS__, 'verwaltung')); }

    public static function verwaltung() {
        if (!current_user_can('manage_woocommerce')) { return; }
        echo '<div class="wrap"><h1>Bestelllink</h1><p>Eingeschaltet steht in den vorhandenen Bestellmails ein Knopf „Meine Bestellung ansehen“. Zusätzliche Mails werden nicht verschickt. Beim Ausschalten sind alle Links sofort ungültig.</p><form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="opb_speichern">';
        wp_nonce_field('opb_speichern');
        echo '<p><label><input type="checkbox" name="ein" value="1"' . (get_option(self::MODUS, 'aus') === 'ein' ? ' checked' : '') . '> Bestelllink einschalten</label></p><p><button class="button button-primary">Speichern</button></p></form></div>';
    }

    public static function speichern() {
        if (!current_user_can('manage_woocommerce')) { wp_die('Keine Berechtigung.'); }
        check_admin_referer('opb_speichern');
        update_option(self::MODUS, isset($_POST['ein']) ? 'ein' : 'aus', true);
        wp_safe_redirect(admin_url('admin.php?page=opb'));
        exit;
    }
}

add_action('plugins_loaded', array('OPB_Bestelllink', 'start'));
