<?php
/**
 * Plugin Name: OPA PETERS – Produktübersicht mit Schnellauswahl
 * Description: Stellt den Kurzbefehl [opa_katalog kategorie="eistorten"] bereit: alle Produkte einer Kategorie, Größe und Menge ohne Seitenwechsel wählen, freiwilliger Filter nach Personenzahl. Ohne den Kurzbefehl auf einer Seite ändert sich nichts.
 * Version: 0.1.0
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Kurzbefehl: [opa_katalog kategorie="eistorten" titel="Unsere Eistorten" schnell="1" ausser="123"]
 *   kategorie  Kurzname der Shopkategorie    schnell  "0" = Kacheln führen zur Produktseite (Pralinen mit Sortenwahl)
 *   ausser     Produktnummern, die nicht erscheinen (z. B. Hochzeitstorte: nur auf Anfrage)
 * Preise, Kaufbarkeit und Prüfungen kommen immer aus WooCommerce. Personenzahlen kommen aus der Zentrale (Plugin „Shop-Abgleich“);
 * fehlen sie, wird nichts angezeigt und der Filter entfällt. Ohne JavaScript führen alle Knöpfe zur Produktseite.
 * Nach dem Hinzufügen meldet die Seite die WooCommerce-Ereignisse „added_to_cart“; ein seitlicher Warenkorb kann sich daran öffnen.
 */
final class OPK_Katalog {
    const VERSION = '0.1.0';
    const WEGE = array('eistorten' => array('Eistorten', '/eistorten/'), 'eispralinen' => array('Eispralinen', '/eispralinen/'), 'eisvitrinen' => array('Eisvitrinen', '/eisvitrinen/'), 'eistonnen' => array('Eistonnen', '/eistonne/'));
    const MAX_MENGE = 999;

    public static function start() {
        add_shortcode('opa_katalog', array(__CLASS__, 'kurzbefehl'));
        add_action('wc_ajax_opk_hinzufuegen', array(__CLASS__, 'hinzufuegen'));
    }

    /** Personenangaben der Zentrale: Produkt- oder Variantennummer -> array(von, bis) */
    public static function personen() {
        $r = class_exists('OPSA_Abgleich') ? OPSA_Abgleich::regeln() : null;
        $p = array();
        foreach ($r ? $r['daten']['produkte'] : array() as $e) {
            if (empty($e['uebernehmen'])) { continue; }
            foreach (array_merge(array($e), $e['varianten']) as $x) {
                if (!empty($x['wp_id']) && !empty($x['personen_von'])) { $p[(int) $x['wp_id']] = array((int) $x['personen_von'], (int) max($x['personen_von'], (int) $x['personen_bis'])); }
            }
        }
        return $p;
    }

    /** Alle sichtbaren, kaufbaren Produkte einer Kategorie; ohne Obergrenze und ohne Dubletten. */
    public static function produkte($kategorie, $ausser, $schnell) {
        $personen = self::personen();
        $liste = array();
        foreach (wc_get_products(array('limit' => -1, 'status' => 'publish', 'category' => array($kategorie), 'orderby' => array('menu_order' => 'ASC', 'title' => 'ASC'))) as $p) {
            $id = (int) $p->get_id();
            if (isset($liste[$id]) || in_array($id, $ausser, true) || !$p->is_visible() || !$p->is_purchasable()) { continue; }
            $groessen = array();
            $direkt = $schnell;
            if ($p->is_type('variable')) {
                foreach ($p->get_children() as $vid) {
                    $v = wc_get_product($vid);
                    if (!$v || $v->get_status() !== 'publish' || !$v->is_purchasable()) { continue; }
                    $werte = array();
                    foreach ($v->get_variation_attributes() as $k => $wert) {
                        if ((string) $wert === '') { $direkt = false; }                                              // „beliebig“: nur auf der Produktseite wählbar
                        $t = strpos($k, 'attribute_pa_') === 0 ? get_term_by('slug', $wert, substr($k, 10)) : null;
                        $werte[] = $t ? $t->name : $wert;
                    }
                    $groessen[] = self::groesse($v, implode(', ', $werte), $personen);
                }
                if (!$groessen) { continue; }
            } elseif ($p->is_type('simple')) {
                $groessen[] = self::groesse($p, '', $personen);
            } else {
                $direkt = false;
            }
            $liste[$id] = array('id' => $id, 'name' => $p->get_name(), 'link' => $p->get_permalink(), 'groessen' => $groessen, 'schnell' => $direkt, 'produkt' => $p);
        }
        return array_values($liste);
    }

    private static function groesse($o, $name, $personen) {
        $id = (int) $o->get_id();
        $max = (int) $o->get_max_purchase_quantity();
        return array('id' => $id, 'name' => $name, 'cent' => (int) round(100 * (float) wc_get_price_to_display($o)), 'da' => $o->is_in_stock(),
            'von' => isset($personen[$id]) ? $personen[$id][0] : 0, 'bis' => isset($personen[$id]) ? $personen[$id][1] : 0,
            'min' => max(1, (int) $o->get_min_purchase_quantity()), 'max' => $max > 0 ? min($max, self::MAX_MENGE) : self::MAX_MENGE);
    }

    public static function euro($cent) { return number_format($cent / 100, 2, ',', '.') . ' €'; }

    public static function personentext($von, $bis) { return $von ? ($von === $bis ? $von : $von . '–' . $bis) . ($bis === 1 ? ' Person' : ' Personen') : ''; }

    public static function kurzbefehl($werte) {
        $a = shortcode_atts(array('kategorie' => 'eistorten', 'titel' => '', 'schnell' => '1', 'ausser' => ''), $werte, 'opa_katalog');
        if (!function_exists('wc_get_products')) { return ''; }
        $kategorie = sanitize_title($a['kategorie']);
        $liste = self::produkte($kategorie, array_map('intval', array_filter(explode(',', $a['ausser']))), $a['schnell'] === '1');
        wp_enqueue_style('opa-katalog', plugins_url('katalog.css', __FILE__), array(), self::VERSION);
        wp_enqueue_script('opa-katalog', plugins_url('katalog.js', __FILE__), array('jquery', 'wc-add-to-cart'), self::VERSION, true);
        $filter = false;
        foreach ($liste as $p) { foreach ($p['groessen'] as $g) { $filter = $filter || $g['von']; } }
        ob_start();
        echo '<section class="opk" data-opk data-ziel="' . esc_url(WC_AJAX::get_endpoint('opk_hinzufuegen')) . '" data-korb="' . esc_url(wc_get_cart_url()) . '">';
        echo '<nav class="opk-wege" aria-label="Bestellen und Mieten">';
        foreach (self::WEGE as $k => $w) { echo '<a href="' . esc_url(home_url($w[1])) . '"' . ($k === $kategorie ? ' aria-current="page"' : '') . '>' . esc_html($w[0]) . '</a>'; }
        echo '</nav>';
        if ($a['titel'] !== '') { echo '<h2 class="opk-titel">' . esc_html($a['titel']) . '</h2>'; }
        if ($filter) {
            echo '<div class="opk-filter" hidden><label>Für wie viele Personen? <span>(optional)</span><input type="number" inputmode="numeric" min="1" max="500" data-opk-personen></label>'
                . '<button type="button" class="opk-neben" data-opk-zurueck hidden>Filter zurücksetzen</button></div>';
        }
        echo '<p class="opk-status" role="status" data-opk-status></p>';
        if (!$liste) { echo '<p>Zurzeit ist in dieser Kategorie nichts bestellbar.</p>'; }
        echo '<ul class="opk-liste">';
        foreach ($liste as $i => $p) { self::kachel($p, $i); }
        echo '</ul>';
        self::dialog();
        echo '</section>';
        return ob_get_clean();
    }

    private static function kachel($p, $i) {
        $g = $p['groessen'];
        $preise = array_column($g, 'cent');
        $da = !$g || in_array(true, array_column($g, 'da'), true);
        $namen = array_filter(array_column($g, 'name'), 'strlen');
        $daten = array('id' => $p['id'], 'name' => $p['name'], 'link' => $p['link'], 'groessen' => $g);
        echo '<li class="opk-kachel" data-opk-produkt="' . esc_attr(wp_json_encode($daten)) . '">';
        echo '<div class="opk-bild">' . $p['produkt']->get_image('woocommerce_thumbnail', array('loading' => $i < 4 ? 'eager' : 'lazy')) . '</div>';
        echo '<div class="opk-text"><h3><a href="' . esc_url($p['link']) . '">' . esc_html($p['name']) . '</a></h3>';
        if ($preise) { echo '<p class="opk-preis">' . (min($preise) < max($preise) ? 'ab ' : '') . esc_html(self::euro(min($preise))) . '</p>'; }
        if ($namen) { echo '<p class="opk-groessen">' . esc_html(implode(' · ', $namen)) . '</p>'; }
        echo '<p class="opk-passt" data-opk-passt hidden></p>';
        if (!$da) { echo '<p class="opk-aus">Zurzeit nicht verfügbar</p><a class="opk-neben" href="' . esc_url($p['link']) . '">Details ansehen</a>'; }
        else { echo '<a class="opk-knopf" href="' . esc_url($p['link']) . '"' . ($p['schnell'] ? ' data-opk-waehlen' : '') . ' aria-label="' . esc_attr($p['name'] . ' auswählen') . '">Auswählen</a>'; }
        echo '</div></li>';
    }

    private static function dialog() {
        echo '<dialog class="opk-dialog" aria-labelledby="opk-dialog-titel"><form method="dialog" data-opk-formular>'
            . '<button type="button" class="opk-zu" data-opk-zu aria-label="Schließen">×</button><div class="opk-dialog-bild" data-opk-bild></div>'
            . '<div class="opk-dialog-text"><h3 id="opk-dialog-titel" tabindex="-1" data-opk-name></h3><fieldset data-opk-groessen><legend>Größe</legend><div></div></fieldset>'
            . '<p class="opk-klein" data-opk-hinweis hidden>Personenzahlen sind ungefähre Empfehlungen.</p>'
            . '<div class="opk-menge"><label for="opk-menge">Menge</label><button type="button" data-opk-schritt="-1" aria-label="Menge verringern">−</button>'
            . '<input id="opk-menge" type="number" inputmode="numeric" required data-opk-menge><button type="button" data-opk-schritt="1" aria-label="Menge erhöhen">+</button></div>'
            . '<p class="opk-klein">Den Abholtermin wählst du an der Kasse. Mögliche Mengenrabatte zeigt der Warenkorb.</p>'
            . '<p class="opk-fehler" role="alert" data-opk-fehler></p><button type="submit" class="opk-knopf" data-opk-kaufen></button>'
            . '<a class="opk-details" data-opk-details>Details und Allergene</a></div></form></dialog>';
    }

    /** Legt genau die gewählte Größe in den Warenkorb – mit denselben Prüfungen wie die Produktseite. Der Preis kommt nie aus der Anfrage. */
    public static function hinzufuegen() {
        $id = isset($_POST['produkt']) ? absint($_POST['produkt']) : 0;
        $menge = isset($_POST['menge']) ? (string) wp_unslash($_POST['menge']) : '';
        $o = $id ? wc_get_product($id) : null;
        if (!ctype_digit($menge) || (int) $menge < 1 || (int) $menge > self::MAX_MENGE) { self::ablehnen(array('Bitte eine gültige Menge eingeben.')); }
        if (!$o || $o->is_type('variable') || !$o->is_purchasable()) { self::ablehnen(array('Dieses Produkt ist zurzeit nicht bestellbar.')); }
        $variante = $o->is_type('variation');
        $produkt = $variante ? (int) $o->get_parent_id() : $id;
        $eltern = $variante ? wc_get_product($produkt) : $o;
        if (!$eltern || $eltern->get_status() !== 'publish' || !$eltern->is_purchasable()) { self::ablehnen(array('Dieses Produkt ist zurzeit nicht bestellbar.')); }     // Saison gilt für das ganze Produkt
        $merkmale = $variante ? $o->get_variation_attributes() : array();
        if (in_array('', array_map('strval', $merkmale), true)) { self::ablehnen(array('Bitte die Auswahl auf der Produktseite treffen.')); }
        $vorher = wc_get_notices();
        wc_clear_notices();
        $ok = apply_filters('woocommerce_add_to_cart_validation', true, $produkt, (int) $menge, $variante ? $id : 0, $merkmale)
            && WC()->cart->add_to_cart($produkt, (int) $menge, $variante ? $id : 0, $merkmale);
        $fehler = array_map(function ($n) { return wp_strip_all_tags(is_array($n) ? $n['notice'] : $n); }, wc_get_notices('error'));
        wc_set_notices($vorher);
        if (!$ok) { self::ablehnen($fehler ? $fehler : array('Das Produkt konnte nicht in den Warenkorb gelegt werden.')); }
        do_action('woocommerce_ajax_added_to_cart', $produkt);
        WC_AJAX::get_refreshed_fragments();                                                                         // antwortet und beendet
    }

    private static function ablehnen($texte) { wp_send_json(array('fehler' => array_values($texte)), 200); }
}

OPK_Katalog::start();
