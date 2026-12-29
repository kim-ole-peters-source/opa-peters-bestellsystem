<?php
/**
 * Plugin Name: OPA PETERS – Warenkorb mit Abholtermin
 * Description: Seitlicher Warenkorb mit Abholtermin, Tagesmengen, Bestellschluss und Mengenrabatt nach den Regeln der Zentrale. Ab Werk ausgeschaltet. Vitrinen und Eistonnen bleiben unverändert bei der vorhandenen Reservierung.
 * Version: 0.1.9
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Schalter (WooCommerce › Warenkorb-Termine): aus (ab Werk), nur Verwalter (Vorschau), alle.
 * Braucht „Shop-Abgleich“ (Regeln der Zentrale) und das vorhandene Reservierungssystem (OPR2_Capacity).
 *
 * Belegung: Es gibt keine zweite Bestandsführung. Belegt wird in der vorhandenen Tabelle über OPR2_Capacity, unter eigenen Bereichen
 * „opw_produkt“ (Nummer der Zentrale) und „opw_gruppe“ (1 Torten, 2 Pralinen), gezählt in Einzelstücken. Geräte („device“) bleiben unberührt.
 * Das bloße Einlegen in den Warenkorb belegt nichts. Beim Absenden: alles vormerken oder nichts, danach gemeinsam bestätigen.
 * Eine Stornierung gibt die Plätze über die vorhandene Kopplung (cancel_order) wieder frei.
 *
 * Solange eingeschaltet, ersetzt das Plugin im Kassenvorgang für Produkte das Terminfeld des Reservierungssystems und dessen Prüfung.
 */
final class OPW_Warenkorb {
    const VERSION = '0.1.9';
    const MODUS = 'opw_modus';                    // aus | verwalter | alle
    const MEHRERE = 'opw_mehrere_tage';           // '1' = verschiedene Abholtage in einer Bestellung
    const GRUPPEN = array('torte' => 1, 'praline' => 2);
    const VERSUCHE = 6;
    const VOLL = array('opr2_sold_out', 'opr2_capacity');
    const MAX_ALTER = 259200;                     // Sekunden: älter darf der Regelstand beim Abschluss nicht sein (3 Tage)
    const EIGENE = array('key', 'product_id', 'variation_id', 'variation', 'quantity', 'data', 'data_hash', 'line_tax_data', 'line_subtotal', 'line_subtotal_tax', 'line_total', 'line_tax', 'opw_eigen');

    private static $erwartet = 0;
    private static $sperre = '';

    public static function start() {
        add_action('admin_menu', array(__CLASS__, 'menue'), 99);
        add_action('admin_post_opw_speichern', array(__CLASS__, 'speichern'));
        add_action('wp_loaded', array(__CLASS__, 'einhaengen'), 5);
    }

    // ------------------------------------------------------------------ Schalter

    public static function voraussetzungen() {
        return class_exists('OPSA_Regeln') && class_exists('OPSA_Abgleich') && class_exists('OPR2_Capacity') && function_exists('WC') && self::daten() !== null;
    }

    public static function aktiv() {
        $m = get_option(self::MODUS, 'aus');
        return ($m === 'alle' || ($m === 'verwalter' && current_user_can('manage_woocommerce'))) && self::voraussetzungen();
    }

    public static function einhaengen() {
        if (!self::aktiv()) { return; }
        if (class_exists('OPR2_Plugin')) {
            $alt = OPR2_Plugin::instance();
            remove_action('woocommerce_after_order_notes', array($alt, 'checkout_pickup_field'));
            remove_action('woocommerce_after_checkout_validation', array($alt, 'validate_checkout'), 20);
            remove_action('woocommerce_checkout_create_order', array($alt, 'save_pickup_date'), 20);
            remove_action('woocommerce_checkout_order_processed', array($alt, 'confirm_woo_capacity'), 20);
        }
        // Die zentrale Buchungsverwaltung (Snippet 165) hängt an deren Stelle ein eigenes Terminfeld samt Prüfung ein. Mit dem Warenkorb gibt es nur einen Termin; Sperrtage von dort gelten weiter (siehe daten()).
        remove_action('woocommerce_after_order_notes', array('OPBM_Central_Booking', 'checkout_field'));
        remove_action('woocommerce_after_checkout_validation', array('OPBM_Central_Booking', 'checkout_validate'), 20);
        add_filter('woocommerce_add_cart_item_data', array(__CLASS__, 'termin_erben'), 20);
        add_action('woocommerce_cart_calculate_fees', array(__CLASS__, 'rabatt'), 99);
        add_action('woocommerce_after_order_notes', array(__CLASS__, 'kasse_termine'));
        add_action('woocommerce_checkout_process', array(__CLASS__, 'termin_weitergeben'), 1);
        add_action('woocommerce_after_checkout_validation', array(__CLASS__, 'kasse_pruefen'), 90, 2);
        add_action('woocommerce_checkout_create_order', array(__CLASS__, 'bestellung_ergaenzen'), 20);
        add_action('woocommerce_checkout_create_order_line_item', array(__CLASS__, 'position_ergaenzen'), 20, 3);
        add_action('woocommerce_checkout_order_processed', array(__CLASS__, 'bestaetigen'), 5, 3);
        add_filter('rest_pre_dispatch', array(__CLASS__, 'umweg_sperren'), 10, 3);
        add_action('wp_enqueue_scripts', array(__CLASS__, 'dateien'));
        add_action('wp_head', array(__CLASS__, 'alten_korb_entfernen'), 1);
        add_action('wp_footer', array(__CLASS__, 'geruest'));
        add_action('woocommerce_add_to_cart', array(__CLASS__, 'gemerkt'), 99, 0);
        add_action('wp_loaded', array(__CLASS__, 'direkt'), 21);                              // WooCommerce verarbeitet „add-to-cart“ bei 20
        foreach (array('stand', 'aendern', 'termin', 'tage', 'uebersicht') as $w) { add_action('wc_ajax_opw_' . $w, array(__CLASS__, 'ajax_' . $w)); }
    }

    // ------------------------------------------------------------------ Regeln und Warenkorb

    public static function jetzt() { return new DateTimeImmutable('now', new DateTimeZone('Europe/Berlin')); }

    /** Regeln der Zentrale plus die Sperrtage, die nur in WordPress gepflegt sind. null = kein gültiger Stand. */
    public static function daten() {
        static $fertig = null, $revision = -1;
        $r = OPSA_Abgleich::regeln();
        if (!$r) { return null; }
        if ($revision === $r['revision']) { return $fertig; }
        $d = $r['daten'];
        if (class_exists('OPBM_Central_Booking')) {
            $s = OPBM_Central_Booking::settings();
            foreach (preg_split('/\R/', isset($s['product_blocked']) ? (string) $s['product_blocked'] : '') as $tag) { if (trim($tag) !== '') { $d['sperren'][] = array('datum' => trim($tag), 'art' => ''); } }
        }
        $revision = $r['revision'];
        return $fertig = $d;
    }

    private static function korb() { return WC()->cart ? WC()->cart->get_cart() : array(); }

    /** Eine Warenkorbzeile in der Form der Regelprüfung; null, wenn die Zentrale das Produkt nicht kennt. */
    private static function zeile($p) {
        $brutto = (isset($p['line_subtotal']) ? $p['line_subtotal'] : 0) + (isset($p['line_subtotal_tax']) ? $p['line_subtotal_tax'] : 0);
        $z = OPSA_Regeln::zeilen(self::daten(), array(array('wp_id' => $p['product_id'], 'variante' => $p['variation_id'], 'menge' => $p['quantity'], 'brutto_cent' => (int) round(100 * $brutto), 'aktion' => empty($p['opw_aktion']) ? 0 : (int) $p['opw_aktion'])), self::jetzt());
        return $z ? $z[0] : null;
    }

    private static function unbekannt($p) {
        if (!empty($p['opw_aktion'])) { unset($p['opw_aktion']); if (self::zeile($p)) { return 'Diese Aktion ist nicht mehr gültig. Das Produkt findest du im normalen Sortiment.'; } }
        return 'Dieses Produkt kann zurzeit nicht online bestellt werden.';
    }

    private static function token() {
        $t = WC()->session->get('opw_token');
        if (!$t) { $t = wp_generate_uuid4(); WC()->session->set('opw_token', $t); }
        return $t;
    }

    /** Fremde Belegung aus der vorhandenen Tabelle, eigene Vormerkung nicht mitgezählt. */
    public static function belegt($von, $bis) {
        global $wpdb;
        $t = OPR2_Capacity::table();
        $aus = array();
        $arten = array_flip(self::GRUPPEN);
        foreach ($wpdb->get_results($wpdb->prepare("SELECT scope, resource_id, booking_date, COUNT(*) AS n FROM $t WHERE scope IN ('opw_produkt','opw_gruppe') AND booking_date BETWEEN %s AND %s
            AND (status='confirmed' OR (status='pending' AND expires_at > UTC_TIMESTAMP())) AND token<>%s GROUP BY scope, resource_id, booking_date", $von, $bis, self::token()), ARRAY_A) as $z) {
            if ($z['scope'] === 'opw_produkt') { $aus[$z['booking_date']]['produkte'][(int) $z['resource_id']] = (int) $z['n']; }
            elseif (isset($arten[(int) $z['resource_id']])) { $aus[$z['booking_date']]['arten'][$arten[(int) $z['resource_id']]] = (int) $z['n']; }
        }
        foreach ($aus as $tag => $b) { $aus[$tag] = $b + array('produkte' => array(), 'arten' => array()); }
        return $aus;
    }

    /** Grund, warum diese Positionen (zusammen mit allem anderen am selben Tag) nicht gehen; '' = geht. */
    private static function grund($korb, $keys, $tag, $belegt) {
        $gewaehlt = $alle = array();
        foreach ($korb as $k => $p) {
            $dabei = in_array($k, $keys, true);
            if (!$dabei && (!isset($p['opw_tag']) || $p['opw_tag'] !== $tag)) { continue; }
            $z = self::zeile($p);
            if (!$z) { if ($dabei) { return self::unbekannt($p); } continue; }
            $alle[] = $z;
            if ($dabei) { $gewaehlt[] = $z; }
        }
        $g = OPSA_Regeln::tag_grund(self::daten(), $gewaehlt, $tag, self::jetzt());
        return $g !== '' ? $g : OPSA_Regeln::mengen_grund(self::daten(), $alle, $tag, $belegt, $gewaehlt);
    }

    private static function naechster($korb, $keys) {
        $heute = self::jetzt();
        $bis = $heute->modify('+' . (int) self::daten()['max_tage_voraus'] . ' days')->format('Y-m-d');
        $belegt = self::belegt($heute->format('Y-m-d'), $bis);
        for ($t = $heute->modify('+1 day'); $t->format('Y-m-d') <= $bis; $t = $t->modify('+1 day')) { if (self::grund($korb, $keys, $t->format('Y-m-d'), $belegt) === '') { return $t->format('Y-m-d'); } }
        return '';
    }

    public static function datum($tag) { return $tag ? (new DateTimeImmutable($tag, new DateTimeZone('UTC')))->format('d.m.Y') : ''; }

    /** Neue Positionen übernehmen den gewählten Wunschtermin. */
    public static function termin_erben($daten) {
        $tag = WC()->session ? (string) WC()->session->get('opw_tag') : '';
        if ($tag !== '' && !isset($daten['opw_tag'])) { $daten['opw_tag'] = $tag; }
        self::token();
        return $daten;
    }

    /** Ändert genau eine Position an ihrem Platz. Gleiche Position mit gleichem Tag wird zusammengelegt. -> neuer Schlüssel */
    private static function umschreiben($key, $neu) {
        $cart = WC()->cart;
        $p = array_merge($cart->cart_contents[$key], $neu);
        $zusatz = array_diff_key($p, array_flip(self::EIGENE));
        $ziel = $cart->generate_cart_id($p['product_id'], $p['variation_id'], $p['variation'], $zusatz);
        $p['key'] = $ziel;
        $inhalt = array();
        foreach ($cart->cart_contents as $k => $q) {
            if ($k === $key) { $k = $ziel; $q = $p; }
            if (isset($inhalt[$k])) { $q['quantity'] += $inhalt[$k]['quantity']; }
            $inhalt[$k] = $q;
        }
        $cart->cart_contents = $inhalt;
        return $ziel;
    }

    public static function rabatt($cart) {
        foreach ($cart->get_fees() as $f) { if ($f->amount < 0) { return; } }                 // nie zwei Rabatte übereinander
        $zeilen = $netto = array();
        foreach ($cart->get_cart() as $p) {
            $z = self::zeile($p);
            if (!$z) { continue; }
            $zeilen[] = $z;
            $summe = $p['line_subtotal'] + $p['line_subtotal_tax'];
            $netto[] = $summe > 0 ? $p['line_subtotal'] / $summe : 0;
        }
        $ab = 0;
        foreach ($zeilen ? OPSA_Regeln::rabatte(self::daten(), $zeilen, self::jetzt()->format('Y-m-d')) : array() as $i => $cent) { $ab += $cent / 100 * $netto[$i]; }
        if ($ab > 0) { $cart->add_fee('Mengenrabatt', -$ab, true); }
    }

    // ------------------------------------------------------------------ Kasse

    public static function kasse_termine() {
        echo '<div id="opw-termine"><h3>Abholung in Schwarzenbek</h3><ul>';
        foreach (self::korb() as $p) { echo '<li>' . esc_html($p['quantity'] . ' × ' . $p['data']->get_name()) . ': <strong>' . (empty($p['opw_tag']) ? 'noch kein Abholtag' : esc_html(self::datum($p['opw_tag']))) . '</strong></li>'; }
        echo '</ul><p><button type="button" class="button" data-opw-oeffnen>Abholtag ändern</button></p></div>';
    }

    /** Andere Bausteine der Webseite lesen den Tag aus dem bisherigen Formularfeld. Dort steht der früheste Abholtag. */
    public static function termin_weitergeben() {
        $tage = array_filter(array_column(self::korb(), 'opw_tag'));
        $_POST['opr2_pickup_date'] = $tage ? min($tage) : '';
    }

    private static function sperren($name) {
        global $wpdb;
        if (self::$sperre === $name) { return true; }
        if ((int) $wpdb->get_var($wpdb->prepare('SELECT GET_LOCK(%s, 15)', $name)) !== 1) { return false; }      // endet mit der Datenbankverbindung
        self::$sperre = $name;
        return true;
    }

    /** Letzte Prüfung vor der Bestellung: alles vormerken oder nichts. */
    public static function kasse_pruefen($eingaben, $fehler) {
        if ($fehler->has_errors()) { return; }
        $token = self::token();
        self::$erwartet = 0;
        if (!self::sperren('opw:' . md5($token))) { $fehler->add('opw_laeuft', 'Deine Bestellung wird gerade verarbeitet. Bitte warte einen Moment.'); return; }
        $fertig = self::fertige_bestellung($token);
        if ($fertig) { $fehler->add('opw_fertig', 'Diese Bestellung ist schon bei uns eingegangen (Nummer ' . $fertig . ').'); return; }
        self::freigeben($token);                                                                       // auch Vormerkungen eines vorher gewählten Tages
        $r = OPSA_Abgleich::regeln();
        if (time() - $r['geholt'] > self::MAX_ALTER) { $fehler->add('opw_regeln', 'Die Abholtage können gerade nicht sicher geprüft werden. Bitte versuche es später noch einmal oder ruf uns an. Dein Warenkorb bleibt erhalten.'); return; }
        $korb = self::korb();
        $belegt = self::belegt(self::jetzt()->format('Y-m-d'), '9999-12-31');
        $bedarf = array();
        foreach ($korb as $k => $p) {
            $name = '„' . wp_strip_all_tags($p['data']->get_name()) . '“: ';
            if (empty($p['opw_tag'])) { $fehler->add('opw_tag', $name . 'Bitte einen Abholtag wählen.'); continue; }
            $g = self::grund($korb, array($k), $p['opw_tag'], $belegt);
            if ($g !== '') { $n = self::naechster($korb, array($k)); $fehler->add('opw_tag', $name . $g . ($n ? ' Der nächste freie Abholtag ist der ' . self::datum($n) . '.' : '')); continue; }
            $z = self::zeile($p);
            foreach (array('opw_produkt' => $z['id'], 'opw_gruppe' => self::GRUPPEN[$z['art']]) as $bereich => $nr) {
                $s = $bereich . '|' . $nr . '|' . $p['opw_tag'];
                if (!isset($bedarf[$s])) { $bedarf[$s] = array($bereich, $nr, $p['opw_tag'], 0, OPSA_Regeln::grenze(self::daten(), $z['art'], $bereich === 'opw_produkt' ? $z['id'] : null, $p['opw_tag']), $z['art']); }
                $bedarf[$s][3] += $z['menge'] * $z['stueck_je'];
            }
        }
        if (count(array_unique(array_filter(array_column($korb, 'opw_tag')))) > 1 && get_option(self::MEHRERE, '0') !== '1') { $fehler->add('opw_tag', 'Bitte wähle für alle Produkte denselben Abholtag.'); }
        if ($fehler->has_errors()) { return; }
        ksort($bedarf);
        foreach ($bedarf as $b) {
            if (!self::hat_mengenregel($b[5])) { continue; }                                                        // ohne jede Tagesmenge nichts zu belegen
            $ok = self::wiederholen(function () use ($b, $token) { return OPR2_Capacity::allocate($b[0], $b[1], $b[2], $b[3], $b[4] === null ? 1000000 : $b[4], $token, 'pending'); });
            if (is_wp_error($ok)) {
                $voll = in_array($ok->get_error_code(), self::VOLL, true);
                self::freigeben($token);
                self::$erwartet = 0;
                $fehler->add('opw_menge', !$voll ? 'Der Abholtag konnte gerade nicht reserviert werden, weil viele Bestellungen gleichzeitig eingehen. Bitte sende die Bestellung noch einmal ab. Dein Warenkorb bleibt erhalten.'
                    : 'Für den ' . self::datum($b[2]) . ' wurde gerade der letzte Platz vergeben. Bitte wähle einen anderen Abholtag. Dein Warenkorb bleibt erhalten.');
                return;
            }
            self::$erwartet += $b[3];
        }
    }

    /** Bei gleichzeitigen Käufern bricht die Datenbank gelegentlich eine Anweisung ab (Verklemmung). Das ist kein voller Tag: noch einmal versuchen. */
    private static function wiederholen($tun) {
        for ($i = 1; ; $i++) {
            $r = $tun();
            $gestoert = $r === false || (is_wp_error($r) && !in_array($r->get_error_code(), self::VOLL, true));
            if (!$gestoert || $i >= self::VERSUCHE) { return $r; }
            usleep(random_int(20000, 80000) * $i);
        }
    }

    private static function freigeben($token) { self::wiederholen(function () use ($token) { return OPR2_Capacity::release_token($token); }); }

    private static function hat_mengenregel($art) {
        foreach (self::daten()['tagesregeln'] as $r) { if ($r['typ'] === 'menge' && $r['art'] === $art) { return true; } }
        return false;
    }

    private static function fertige_bestellung($token) { return (int) get_option('opw_fertig_' . md5($token), 0); }

    public static function bestellung_ergaenzen($bestellung) {
        $tage = array_filter(array_column(self::korb(), 'opw_tag'));
        if (!$tage) { return; }
        $bestellung->update_meta_data('_opr2_pickup_date', min($tage));
        $bestellung->update_meta_data('_opr2_pickup_location', 'Schwarzenbek');
        $bestellung->update_meta_data('_opw_revision', OPSA_Abgleich::regeln()['revision']);
    }

    public static function position_ergaenzen($position, $key, $p) {
        $z = self::zeile($p);
        if (!$z || empty($p['opw_tag'])) { return; }
        $position->add_meta_data('Abholung', self::datum($p['opw_tag']), true);
        $position->add_meta_data('_opw_tag', $p['opw_tag'], true);
        if ($z['aktion']) { $position->add_meta_data('Aktion', $z['aktion']['name'], true); }
        $position->add_meta_data('_op_produkt_id', $z['id'], true);
        $position->add_meta_data('_op_stueck_je', $z['stueck_je'], true);
    }

    /** Vor Zahlung und Bestätigungsmail. Fehlt eine Vormerkung, gibt es keine Zusage. */
    public static function bestaetigen($id, $eingaben = null, $bestellung = null) {
        $token = self::token();
        $n = self::$erwartet ? (int) self::wiederholen(function () use ($token, $id) { return OPR2_Capacity::confirm_token($token, $id); }) : 0;
        if ($n !== self::$erwartet) {
            self::wiederholen(function () use ($id) { return OPR2_Capacity::cancel_order($id); });
            self::freigeben($token);
            if ($bestellung) { $bestellung->add_order_note('Nicht bestätigt: Die Tagesmenge konnte nicht vollständig belegt werden (' . $n . ' von ' . self::$erwartet . ').'); }
            throw new Exception('Deine Bestellung konnte nicht bestätigt werden, weil sich die freien Abholtage gerade geändert haben. Bitte versuche es noch einmal.');
        }
        update_option('opw_fertig_' . md5($token), (int) $id, false);
        WC()->session->set('opw_token', null);
        WC()->session->set('opw_tag', null);
    }

    /** Die Kasse über die WooCommerce-Schnittstelle kennt die Termine nicht und darf die Prüfung nicht umgehen. */
    public static function umweg_sperren($ergebnis, $server, $anfrage) {
        if ($anfrage->get_method() !== 'GET' && preg_match('#^/wc/store(/v\d+)?/checkout#', $anfrage->get_route())) {
            return new WP_Error('opw_kasse', 'Bitte schließe die Bestellung über die Kasse ab.', array('status' => 403));
        }
        return $ergebnis;
    }

    // ------------------------------------------------------------------ Seitlicher Warenkorb

    /** Reiner Text für das Skript, das ihn nie als HTML einsetzt. */
    private static function text($t) { return html_entity_decode(wp_strip_all_tags($t), ENT_QUOTES, 'UTF-8'); }

    public static function euro($betrag) { return number_format((float) $betrag, 2, ',', '.') . ' €'; }

    public static function stand($meldung = '') {
        WC()->cart->calculate_totals();
        $korb = self::korb();
        $belegt = $korb ? self::belegt(self::jetzt()->format('Y-m-d'), '9999-12-31') : array();
        $zeilen = $regel = array();
        $rabatt = 0;
        foreach ($korb as $k => $p) {
            $o = $p['data'];
            $varianten = array();
            $eltern = $p['variation_id'] ? wc_get_product($p['product_id']) : null;
            foreach ($eltern ? $eltern->get_children() : array() as $vid) {
                $v = wc_get_product($vid);
                if ($v && ((int) $vid === (int) $p['variation_id'] || ($v->is_purchasable() && $v->is_in_stock() && !in_array('', array_map('strval', $v->get_variation_attributes()), true)))) {
                    $varianten[] = array('id' => (int) $vid, 'name' => self::text(wc_get_formatted_variation($v, true, false)), 'preis' => self::euro(wc_get_price_to_display($v)));
                }
            }
            $z = self::zeile($p);
            if ($z) { $regel[] = $z; }
            $tag = empty($p['opw_tag']) ? '' : $p['opw_tag'];
            $grund = !$z ? self::unbekannt($p) : ($tag !== '' ? self::grund($korb, array($k), $tag, $belegt) : '');
            $n = $grund !== '' && $z ? self::naechster($korb, array($k)) : '';
            $max = (int) $o->get_max_purchase_quantity();
            $zeilen[] = array('key' => $k, 'name' => self::text($eltern ? $eltern->get_name() : $o->get_name()), 'link' => $o->get_permalink(), 'bild' => $o->get_image_id() ? (string) wp_get_attachment_image_url($o->get_image_id(), 'woocommerce_thumbnail') : '',
                'menge' => (int) $p['quantity'], 'max' => $max > 0 ? $max : 999, 'variante' => (int) $p['variation_id'], 'varianten' => $varianten, 'preis' => self::euro($p['line_subtotal'] + $p['line_subtotal_tax']),
                'tag' => $tag, 'tag_text' => self::datum($tag), 'aktion' => $z && $z['aktion'] ? $z['aktion']['name'] : '', 'fehler' => $grund, 'naechster' => $n, 'naechster_text' => self::datum($n));
        }
        foreach (WC()->cart->get_fees() as $f) { if ($f->total < 0) { $rabatt += $f->total + $f->tax; } }
        $tage = array_values(array_unique(array_filter(array_column($zeilen, 'tag'))));
        sort($tage);
        return array('zeilen' => $zeilen, 'anzahl' => array_sum(array_column($zeilen, 'menge')), 'tage' => array_map(array(__CLASS__, 'datum'), $tage), 'mehrere' => get_option(self::MEHRERE, '0') === '1',
            'wunschtag' => (string) WC()->session->get('opw_tag'), 'rabatt' => $rabatt < 0 ? self::euro($rabatt) : '', 'hinweis' => OPSA_Regeln::naechste_stufe(self::daten(), $regel, self::jetzt()->format('Y-m-d')),
            'summe' => self::euro(WC()->cart->get_total('edit')), 'bereit' => $zeilen && !array_filter($zeilen, function ($z) { return $z['tag'] === '' || $z['fehler'] !== ''; }), 'meldung' => $meldung);
    }

    /** Eigene Kopfzeile statt Einmalschlüssel: Seiten dürfen im Zwischenspeicher liegen, fremde Webseiten können sie trotzdem nicht setzen. */
    private static function eingang() {
        nocache_headers();
        if (!isset($_SERVER['HTTP_X_OPW'])) { wp_send_json(array('meldung' => 'Ungültige Anfrage.'), 403); }
    }

    private static function feld($name) { return isset($_POST[$name]) && is_string($_POST[$name]) ? sanitize_text_field(wp_unslash($_POST[$name])) : ''; }

    public static function ajax_stand() { self::eingang(); wp_send_json(self::stand()); }

    /** Menge oder Größe einer Position ändern; Menge 0 entfernt sie. */
    public static function ajax_aendern() {
        self::eingang();
        $key = self::feld('key');
        $korb = self::korb();
        if (!isset($korb[$key])) { wp_send_json(self::stand('Diese Position ist nicht mehr im Warenkorb.')); }
        $p = $korb[$key];
        $menge = self::feld('menge');
        $variante = (int) self::feld('variante');
        if ($menge === '0') { WC()->cart->remove_cart_item($key); wp_send_json(self::stand()); }
        if ($menge !== '' && (!ctype_digit($menge) || (int) $menge > 999)) { wp_send_json(self::stand('Bitte eine gültige Menge eingeben.')); }
        $neu = array('quantity' => $menge === '' ? $p['quantity'] : (int) $menge);
        if ($variante && $variante !== (int) $p['variation_id']) {
            $v = wc_get_product($variante);
            $eltern = wc_get_product($p['product_id']);
            if (!$v || !$v->is_type('variation') || (int) $v->get_parent_id() !== (int) $p['product_id'] || !$v->is_purchasable() || !$v->is_in_stock() || !$eltern->is_purchasable() || in_array('', array_map('strval', $v->get_variation_attributes()), true)) {
                wp_send_json(self::stand('Diese Größe ist zurzeit nicht verfügbar.'));
            }
            $neu += array('variation_id' => $variante, 'variation' => $v->get_variation_attributes(), 'data' => $v, 'data_hash' => wc_get_cart_item_data_hash($v));
        }
        $o = isset($neu['data']) ? $neu['data'] : $p['data'];
        $max = (int) $o->get_max_purchase_quantity();
        if ($max > 0 && $neu['quantity'] > $max) { wp_send_json(self::stand('Davon sind höchstens ' . $max . ' Stück möglich.')); }
        wc_clear_notices();
        if (!apply_filters('woocommerce_update_cart_validation', true, $key, $p, $neu['quantity'])) {
            $m = array_map(function ($n) { return wp_strip_all_tags($n['notice']); }, wc_get_notices('error'));
            wc_clear_notices();
            wp_send_json(self::stand($m ? implode(' ', $m) : 'Diese Änderung ist nicht möglich.'));
        }
        self::umschreiben($key, $neu);
        wp_send_json(self::stand());
    }

    /** Abholtag für alle (ohne key) oder eine Position. Eigene Tage einzelner Positionen bleiben beim gemeinsamen Ändern erhalten. */
    public static function ajax_termin() {
        self::eingang();
        wp_send_json(self::stand(self::termin_setzen(self::feld('tag'), self::feld('key'))));
    }

    /** Wunschtermin (oder den Tag einer einzelnen Position) setzen, '' nimmt ihn zurück. Eigene Tage einzelner Positionen bleiben. Rückgabe: Hinderungsgrund oder ''; bei einem Grund ändert sich nichts. */
    private static function termin_setzen($tag, $key = '') {
        $korb = self::korb();
        $mehrere = get_option(self::MEHRERE, '0') === '1';
        if ($tag === '') {
            WC()->session->set('opw_tag', null);
            foreach (array_keys($korb) as $k) { if (empty($korb[$k]['opw_eigen']) && isset(WC()->cart->cart_contents[$k])) { unset(WC()->cart->cart_contents[$k]['opw_tag']); self::umschreiben($k, array()); } }
            return '';
        }
        if ($key !== '' && !isset($korb[$key])) { return 'Diese Position ist nicht mehr im Warenkorb.'; }
        $einzeln = $mehrere && $key !== '';
        $keys = $einzeln ? array($key) : array_keys(array_filter($korb, function ($p) use ($mehrere) { return !$mehrere || empty($p['opw_eigen']); }));
        $g = self::grund($korb, $keys, $tag, self::belegt($tag, $tag));
        if ($g !== '') { $n = self::naechster($korb, $keys); return $g . ($n ? ' Der nächste freie Abholtag ist der ' . self::datum($n) . '.' : ''); }
        if (!$einzeln) { WC()->session->set('opw_tag', $tag); }
        foreach ($keys as $k) { self::umschreiben($k, array('opw_tag' => $tag, 'opw_eigen' => $einzeln)); }
        return '';
    }

    /** Für die Produktübersicht: ist der Warenkorb überhaupt eingeschaltet? (Die Seite kann im Zwischenspeicher liegen, geprüft wird je Besucher erst in ajax_uebersicht.) */
    public static function eingeschaltet() { return get_option(self::MODUS, 'aus') !== 'aus' && self::voraussetzungen(); }

    /** Frühester Abholtag je Produkt (kleinste Menge) und, bei gesetztem Wunschtermin, was an diesem Tag geht. */
    public static function ajax_uebersicht() {
        self::eingang();
        $meldung = '';
        $aktion = (int) self::feld('aktion');
        $daten = self::daten();
        $jetzt = self::jetzt();
        $heute = $jetzt->format('Y-m-d');
        $max = $jetzt->modify('+' . (int) $daten['max_tage_voraus'] . ' days')->format('Y-m-d');
        $belegt = self::belegt($heute, $max);
        $zeilen = array();
        foreach ($daten['produkte'] as $p) {
            $kleinste = 0;
            $stueck = PHP_INT_MAX;
            foreach ($p['varianten'] as $v) { $n = (int) ($v['stueck'] ?: $p['stueck'] ?: 1); if ($n < $stueck) { $stueck = $n; $kleinste = (int) $v['wp_id']; } }
            $z = $p['wp_id'] ? OPSA_Regeln::zeilen($daten, array(array('wp_id' => $p['wp_id'], 'variante' => $kleinste, 'menge' => 1, 'aktion' => $aktion)), $jetzt) : null;
            if ($z) { $zeilen[(int) $p['wp_id']] = $z; }
        }
        $geht = function ($tag) use ($daten, $zeilen, $jetzt, $belegt) {
            return array_keys(array_filter($zeilen, function ($z) use ($daten, $tag, $jetzt, $belegt) { return OPSA_Regeln::tag_grund($daten, $z, $tag, $jetzt) === '' && OPSA_Regeln::mengen_grund($daten, $z, $tag, $belegt) === ''; }));
        };
        $frueh = array();
        foreach ($zeilen as $id => $z) { $frueh[$id] = OPSA_Regeln::naechster_tag($daten, $z, $jetzt, $belegt); }
        if (self::feld('setzen') === '1') {
            $tag = self::feld('tag');
            if ($tag !== '' && !$geht($tag)) {
                $spaeter = array_filter($frueh, 'strlen');
                $meldung = 'Am gewählten Tag ist keine Abholung möglich.' . ($spaeter ? ' Der früheste freie Abholtag ist der ' . self::datum(min($spaeter)) . '.' : '');
            } else {
                $grund = self::termin_setzen($tag);
                WC()->cart->calculate_totals();                                    // erst dabei merkt sich WooCommerce den geänderten Warenkorb
                $n = count(array_filter(self::korb(), function ($p) { return empty($p['opw_eigen']); }));
                if ($grund !== '') { $meldung = 'Der Abholtag im Warenkorb bleibt unverändert: ' . $grund; }
                elseif ($n) { $meldung = $tag === '' ? 'Auch im Warenkorb ist jetzt kein Abholtag mehr gewählt.' : 'Der Abholtag gilt auch für deinen Warenkorb.'; }
                if ($grund === '' && $tag !== '') { WC()->session->set_customer_session_cookie(true); }                 // sonst merkt sich WooCommerce ohne Warenkorb nichts
            }
        }
        $wunsch = (string) WC()->session->get('opw_tag');
        if ($wunsch !== '' && $wunsch <= $heute) { $wunsch = ''; }
        $frei = $wunsch === '' ? array() : $geht($wunsch);
        wp_send_json(array('wunsch' => $wunsch, 'von' => $jetzt->modify('+1 day')->format('Y-m-d'), 'bis' => $max, 'frueh' => (object) $frueh, 'frei' => $frei, 'meldung' => $meldung));
    }

    public static function ajax_tage() {
        self::eingang();
        $monat = self::feld('monat');
        $korb = self::korb();
        $key = self::feld('key');
        $mehrere = get_option(self::MEHRERE, '0') === '1';
        $keys = $mehrere && isset($korb[$key]) ? array($key) : array_keys(array_filter($korb, function ($p) use ($mehrere) { return !$mehrere || empty($p['opw_eigen']); }));
        if (!preg_match('/^20\d\d-(0[1-9]|1[0-2])$/', $monat)) {                                                        // beim Öffnen: Monat des gewählten, sonst des nächsten freien Tages
            $gewaehlt = array_filter(array_map(function ($k) use ($korb) { return empty($korb[$k]['opw_tag']) ? '' : $korb[$k]['opw_tag']; }, $keys));
            $ziel = $gewaehlt ? min($gewaehlt) : self::naechster($korb, $keys);
            $monat = $ziel >= self::jetzt()->format('Y-m-d') ? substr($ziel, 0, 7) : self::jetzt()->format('Y-m');
        }
        $erster = new DateTimeImmutable($monat . '-01', new DateTimeZone('UTC'));
        $belegt = self::belegt($monat . '-01', $erster->format('Y-m-t'));
        $tage = array();
        for ($i = 1; $i <= (int) $erster->format('t'); $i++) { $t = sprintf('%s-%02d', $monat, $i); $tage[$t] = self::grund($korb, $keys, $t, $belegt); }
        wp_send_json(array('monat' => $monat, 'start' => (int) $erster->format('N'), 'tage' => $tage));
    }

    public static function dateien() {
        wp_enqueue_style('opw', plugins_url('korb.css', __FILE__), array(), self::VERSION);
        wp_enqueue_script('opw', plugins_url('korb.js', __FILE__), array('jquery'), self::VERSION, true);
    }

    /** Die Webseite hat einen älteren seitlichen Warenkorb (#opk-wurzel). Er wird entfernt, bevor sein Skript startet, sonst gingen zwei auf. */
    public static function alten_korb_entfernen() {
        echo "<script>new MutationObserver(function(l,b){var w=document.getElementById('opk-wurzel');if(w){w.remove();b.disconnect();}}).observe(document.documentElement,{childList:true,subtree:true});</script>\n";
    }

    private static $rein = false;

    /** Mit diesem Seitenaufruf wurde etwas in den Warenkorb gelegt (nicht über wc-ajax, dort öffnet das Skript selbst). */
    public static function gemerkt() {
        if (!isset($_REQUEST['add-to-cart'])) { return; }
        self::$rein = true;
        if (isset($_POST['opw_direkt'])) {                                                    // andere Bausteine leiten nach dem Einlegen weiter, hier wird aber nur das Ergebnis gebraucht
            add_filter('woocommerce_add_to_cart_redirect', '__return_false', PHP_INT_MAX);
            add_filter('pre_option_woocommerce_cart_redirect_after_add', function () { return 'no'; }, PHP_INT_MAX);
        }
        if (!defined('DONOTCACHEPAGE')) { define('DONOTCACHEPAGE', true); }                   // sonst sähen auch andere Besucher den geöffneten Warenkorb
    }

    /** Kaufformulare ohne Neuladen: Geprüft und hinzugefügt hat WooCommerce selbst, hier geht nur das Ergebnis zurück. */
    public static function direkt() {
        if (!isset($_POST['opw_direkt'], $_REQUEST['add-to-cart'])) { return; }
        wc_clear_notices();                                                                   // Erfolg zeigt der Warenkorb; bei Fehlern schickt das Skript das Formular normal ab, dann erscheint die Meldung wie gewohnt
        nocache_headers();
        wp_send_json(array('rein' => self::$rein));
    }

    public static function geruest() {
        echo '<dialog class="opw" data-opw data-ajax="' . esc_url(WC_AJAX::get_endpoint('%%endpoint%%')) . '" data-kasse="' . esc_url(wc_get_checkout_url()) . '" data-korb="' . esc_url(wc_get_cart_url()) . '" data-ist-kasse="' . (is_checkout() ? 1 : 0) . '"' . (self::$rein ? ' data-auf="1"' : '') . ' aria-labelledby="opw-titel">'
            . '<div class="opw-kopf"><h2 id="opw-titel" tabindex="-1">Dein Warenkorb</h2><button type="button" data-opw-zu aria-label="Warenkorb schließen">×</button></div>'
            . '<p class="opw-klein" data-opw-kurz></p><p class="opw-meldung" role="alert" data-opw-meldung></p><div class="opw-inhalt" data-opw-inhalt></div><div class="opw-fuss" data-opw-fuss></div></dialog>';
    }

    // ------------------------------------------------------------------ Verwaltung

    public static function menue() { add_submenu_page('woocommerce', 'Warenkorb-Termine', 'Warenkorb-Termine', 'manage_woocommerce', 'opw', array(__CLASS__, 'seite')); }

    public static function seite() {
        if (!current_user_can('manage_woocommerce')) { return; }
        $m = get_option(self::MODUS, 'aus');
        echo '<div class="wrap"><h1>Warenkorb mit Abholtermin</h1>';
        if (!self::voraussetzungen()) { echo '<div class="notice notice-warning inline"><p>Noch nicht einsatzbereit: Es fehlen der Shop-Abgleich mit geholten Regeln oder das Reservierungssystem. Bis dahin gilt die bisherige Kasse.</p></div>'; }
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="opw_speichern">';
        wp_nonce_field('opw_speichern');
        foreach (array('aus' => 'Aus: bisherige Kasse', 'verwalter' => 'Vorschau: nur angemeldete Verwalter', 'alle' => 'Ein: alle Kunden') as $w => $t) { echo '<p><label><input type="radio" name="modus" value="' . esc_attr($w) . '"' . ($m === $w ? ' checked' : '') . '> ' . esc_html($t) . '</label></p>'; }
        echo '<p><label><input type="checkbox" name="mehrere" value="1"' . (get_option(self::MEHRERE, '0') === '1' ? ' checked' : '') . '> Verschiedene Abholtage in einer Bestellung erlauben (erst einschalten, wenn die Zentrale Termine je Position anzeigt)</label></p><p><button class="button button-primary">Speichern</button></p></form></div>';
    }

    public static function speichern() {
        if (!current_user_can('manage_woocommerce')) { wp_die('Keine Berechtigung.'); }
        check_admin_referer('opw_speichern');
        $m = self::feld('modus');
        update_option(self::MODUS, in_array($m, array('verwalter', 'alle'), true) ? $m : 'aus', true);
        update_option(self::MEHRERE, self::feld('mehrere') === '1' ? '1' : '0', true);
        wp_safe_redirect(admin_url('admin.php?page=opw'));
        exit;
    }
}

OPW_Warenkorb::start();
