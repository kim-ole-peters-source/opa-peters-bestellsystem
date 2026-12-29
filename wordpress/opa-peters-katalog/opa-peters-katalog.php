<?php
/**
 * Plugin Name: OPA PETERS – Produktübersicht mit Schnellauswahl
 * Description: Stellt den Kurzbefehl [opa_katalog kategorie="eistorten"] bereit: alle Produkte einer Kategorie, Größe und Menge ohne Seitenwechsel wählen, freiwilliger Filter nach Personenzahl. Zeigt außerdem Verkaufsaktionen der Zentrale: [opa_aktionen platz="start"] und Seiten unter /aktion/NAME/. Ohne Kurzbefehl und ohne freigegebene Aktion ändert sich nichts.
 * Version: 0.3.2
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Kurzbefehl: [opa_katalog kategorie="eistorten" titel="Unsere Eistorten" schnell="1" ausser="123"]
 *   kategorie  Kurzname der Shopkategorie    schnell  "0" = Kacheln führen zur Produktseite (Pralinen mit Sortenwahl)
 *   ausser     Produktnummern, die nicht erscheinen (z. B. Hochzeitstorte: nur auf Anfrage)
 * Aktionen: [opa_aktionen platz="start"] zeigt den Hinweis auf der Startseite, platz="kategorie" die Aktionsprodukte im Shop, /aktion/NAME/ die eigene Seite.
 *   Jeder Platz erscheint nur, wenn er in der Zentrale für diese Aktion angehakt ist und die Aktion gerade läuft.
 * Preise, Kaufbarkeit und Prüfungen kommen immer aus WooCommerce. Personenzahlen kommen aus der Zentrale (Plugin „Shop-Abgleich“);
 * fehlen sie, wird nichts angezeigt und der Filter entfällt. Ohne JavaScript führen alle Knöpfe zur Produktseite.
 * Nach dem Hinzufügen meldet die Seite die WooCommerce-Ereignisse „added_to_cart“; ein seitlicher Warenkorb kann sich daran öffnen.
 */
final class OPK_Katalog {
    const VERSION = '0.3.2';
    const WEGE = array('eistorten' => array('Eistorten', '/eistorten/'), 'eispralinen' => array('Eispralinen', '/eispralinen/'), 'eisvitrinen' => array('Eisvitrinen', '/eisvitrinen/'), 'eistonnen' => array('Eistonnen', '/eistonne/'));
    const MAX_MENGE = 999;

    public static function start() {
        add_shortcode('opa_katalog', array(__CLASS__, 'kurzbefehl'));
        add_shortcode('opa_aktionen', array(__CLASS__, 'aktionen_kurzbefehl'));
        add_shortcode('opa_produktinfo', array(__CLASS__, 'produktinfo'));
        add_action('template_redirect', array(__CLASS__, 'aktionsseite'), 1);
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

    // ------------------------------------------------------------------ Aktionen der Zentrale

    private static function regeldaten() { $r = class_exists('OPSA_Abgleich') ? OPSA_Abgleich::regeln() : null; return $r ? $r['daten'] : null; }

    /** 'kommt' | 'läuft' | 'vorbei' nach der Uhr in Schwarzenbek */
    public static function aktion_lage($a, $zeit = null) {
        $jetzt = ($zeit ?: new DateTimeImmutable('now', new DateTimeZone('Europe/Berlin')))->format('Y-m-d\TH:i');
        return $jetzt < $a['von'] ? 'kommt' : ($jetzt < $a['bis'] ? 'läuft' : 'vorbei');
    }

    /** Laufende Aktionen für einen Platz. */
    public static function aktionen($platz) {
        $d = self::regeldaten();
        return array_values(array_filter($d && isset($d['aktionen']) ? $d['aktionen'] : array(), function ($a) use ($platz) { return in_array($platz, $a['plaetze'], true) && self::aktion_lage($a) === 'läuft'; }));
    }

    private static function aktion_wp_ids($a) {
        $ids = array();
        foreach (self::regeldaten()['produkte'] as $p) { $i = array_search($p['id'], $a['produkte'], true); if ($i !== false) { $ids[$i] = (int) $p['wp_id']; } }
        ksort($ids);
        return array_values($ids);
    }

    private static function aktion_ende($a) { return (new DateTimeImmutable($a['bis'], new DateTimeZone('Europe/Berlin')))->getTimestamp(); }

    private static function aktion_frist($a) { $e = new DateTimeImmutable($a['bis']); return 'Bestellbar bis ' . $e->format('d.m.Y') . ', ' . $e->format('H:i') . ' Uhr'; }

    private static function aktion_kopf($a, $stufe) {
        $t = '<div class="opk-aktion-kopf">' . ($a['bild_url'] !== '' ? '<img src="' . esc_url($a['bild_url']) . '" alt="' . esc_attr($a['bild_alt']) . '" loading="lazy">' : '') . '<div><' . $stufe . '>' . esc_html($a['name']) . '</' . $stufe . '>';
        foreach (preg_split('/\R+/', trim((string) $a['beschreibung'])) as $z) { if ($z !== '') { $t .= '<p>' . esc_html($z) . '</p>'; } }
        $abhol = ($a['abhol_von'] !== '' ? ' ab ' . (new DateTimeImmutable($a['abhol_von']))->format('d.m.Y') : '') . ($a['abhol_bis'] !== '' ? ' bis ' . (new DateTimeImmutable($a['abhol_bis']))->format('d.m.Y') : '');
        return $t . '<p class="opk-frist">' . esc_html(self::aktion_frist($a) . ($abhol !== '' ? ' · Abholung' . $abhol : '')) . '</p></div></div>';
    }

    public static function aktionen_kurzbefehl($werte) {
        $w = shortcode_atts(array('platz' => 'start'), $werte, 'opa_aktionen');
        $platz = $w['platz'] === 'kategorie' ? 'kategorie' : 'start';
        $aus = '';
        foreach (self::aktionen($platz) as $a) {
            $liste = self::produkte('', array(), true, self::aktion_wp_ids($a));
            if (!$liste) { continue; }                                                                                // Saison vorbei oder nichts kaufbar: keine Werbung
            if ($platz === 'kategorie') { $aus .= self::ausgeben($liste, '', '', $a); continue; }
            self::dateien();
            $ziel = in_array('seite', $a['plaetze'], true) ? '/aktion/' . $a['slug'] . '/' : self::WEGE[self::aktion_art($a) === 'praline' ? 'eispralinen' : 'eistorten'][1];
            $aus .= '<aside class="opk opk-banner" data-opk-ende="' . self::aktion_ende($a) . '" aria-label="Aktion">' . self::aktion_kopf($a, 'h2') . '<a class="opk-knopf" href="' . esc_url(home_url($ziel)) . '">Zur Aktion</a></aside>';
        }
        return $aus;
    }

    private static function aktion_art($a) { foreach (self::regeldaten()['produkte'] as $p) { if (in_array($p['id'], $a['produkte'], true)) { return $p['art']; } } return 'torte'; }

    /** Inhalt der eigenen Aktionsseite; null = diese Adresse gibt es nicht. -> array(Titel, HTML, läuft) */
    public static function aktionsseite_inhalt($slug) {
        $d = self::regeldaten();
        foreach ($d && isset($d['aktionen']) ? $d['aktionen'] : array() as $a) {
            if ($a['slug'] !== $slug || !in_array('seite', $a['plaetze'], true)) { continue; }
            $lage = self::aktion_lage($a);
            if ($lage === 'kommt') { return null; }
            $liste = $lage === 'läuft' ? self::produkte('', array(), true, self::aktion_wp_ids($a)) : array();
            if ($liste) { return array($a['name'], self::ausgeben($liste, '', '', $a, 'h1'), true); }
            self::dateien();
            return array($a['name'], '<section class="opk"><h1>' . esc_html($a['name']) . '</h1><p>Diese Aktion ist beendet. Unser reguläres Sortiment findest du hier:</p>' . self::wege('') . '</section>', false);
        }
        return null;
    }

    /** /aktion/NAME/ ohne angelegte WordPress-Seite. Gibt es dort eine echte Seite, hat sie Vorrang. */
    public static function aktionsseite() {
        if (!is_404() || !preg_match('~/aktion/([a-z0-9-]{1,80})/?$~', (string) parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH), $m)) { return; }
        $s = self::aktionsseite_inhalt($m[1]);
        if (!$s) { return; }
        global $wp_query;
        $wp_query->is_404 = false;
        status_header(200);
        if (!defined('DONOTCACHEPAGE')) { define('DONOTCACHEPAGE', true); }                                           // Beginn und Ende gelten auf die Minute
        nocache_headers();
        add_filter('pre_get_document_title', function () use ($s) { return $s[0] . ' – OPA PETERS'; }, 99);
        if (!$s[2]) { add_filter('wp_robots', function ($r) { $r['noindex'] = true; return $r; }, 99); }
        get_header();
        echo '<main class="opk-seite">' . $s[1] . '</main>';
        get_footer();
        exit;
    }

    // ------------------------------------------------------------------ Produkte

    /** Alle sichtbaren, kaufbaren Produkte einer Kategorie oder einer Nummernliste; ohne Obergrenze und ohne Dubletten. */
    public static function produkte($kategorie, $ausser, $schnell, $nummern = null) {
        $personen = self::personen();
        $liste = array();
        $pralinen = array();                                                                                          // in Aktionen: Sortenwahl nur auf der Produktseite
        if ($nummern !== null) { foreach (self::regeldaten()['produkte'] as $e) { if ($e['art'] === 'praline') { $pralinen[] = (int) $e['wp_id']; } } }
        $alle = $nummern === null ? wc_get_products(array('limit' => -1, 'status' => 'publish', 'category' => array($kategorie), 'orderby' => array('menu_order' => 'ASC', 'title' => 'ASC')))
            : array_filter(array_map('wc_get_product', $nummern), function ($p) { return $p && $p->get_status() === 'publish'; });
        foreach ($alle as $p) {
            $id = (int) $p->get_id();
            if (isset($liste[$id]) || in_array($id, $ausser, true) || !$p->is_visible() || !$p->is_purchasable()) { continue; }
            $groessen = array();
            $direkt = $schnell && !in_array($id, $pralinen, true);
            if ($p->is_type('variable')) {
                foreach ($p->get_children() as $vid) {
                    $v = wc_get_product($vid);
                    if (!$v || $v->get_status() !== 'publish' || !$v->is_purchasable()) { continue; }
                    if (in_array('', array_map('strval', $v->get_variation_attributes()), true)) { $direkt = false; }       // „beliebig“: nur auf der Produktseite wählbar
                    $groessen[] = self::groesse($v, self::groessenname($v), $personen);
                }
                if (!$groessen) { continue; }
            } elseif ($p->is_type('simple')) {
                $groessen[] = self::groesse($p, '', $personen);
            } else {
                $direkt = false;
            }
            $liste[$id] = array('id' => $id, 'name' => html_entity_decode($p->get_name(), ENT_QUOTES, 'UTF-8'), 'link' => $p->get_permalink(), 'groessen' => $groessen, 'schnell' => $direkt, 'produkt' => $p);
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
        return self::ausgeben($liste, $kategorie, $a['titel']);
    }

    /** Für die Produktseite: frühester Abholtag, Personenzahlen, Zutaten und Allergene (nur geprüfte Angaben der Zentrale), eigene Texte zum Aufklappen. */
    public static function produktinfo($werte) {
        $a = shortcode_atts(array('produkt' => '', 'transport' => '', 'aufbewahrung' => '', 'abholung' => 'Abholung in Schwarzenbek, Zahlung bei Abholung.'), $werte, 'opa_produktinfo');
        $id = (int) $a['produkt'] ?: (int) get_the_ID();
        $p = $id && function_exists('wc_get_product') ? wc_get_product($id) : null;
        if (!$p || $p->is_type('variation') || $p->get_status() !== 'publish') { return ''; }
        self::dateien();
        $e = null;
        $d = self::regeldaten();
        foreach ($d ? $d['produkte'] : array() as $x) { if ((int) $x['wp_id'] === $id && !empty($x['uebernehmen'])) { $e = $x; break; } }
        $termin = self::termin_adresse();
        $h = '<section class="opk opk-info" aria-label="Informationen zum Produkt"' . ($termin !== '' ? ' data-opk-info="' . $id . '" data-termin="' . esc_url($termin) . '"' : '') . '><p class="opk-frueh" data-opk-info-tag role="status"></p>';
        $personen = self::personen();
        $groessen = '';
        foreach ($p->is_type('variable') ? $p->get_children() : array() as $vid) {
            $v = isset($personen[(int) $vid]) ? wc_get_product($vid) : null;
            if ($v && $v->get_status() === 'publish' && $v->is_purchasable()) { $groessen .= '<li>' . esc_html(self::groessenname($v) . ': ' . self::personentext($personen[(int) $vid][0], $personen[(int) $vid][1])) . '</li>'; }
        }
        if ($groessen !== '') { $h .= self::aufklappen('Für wie viele Personen?', '<ul>' . $groessen . '</ul><p class="opk-klein">Ungefähre Empfehlungen.</p>'); }
        $l = $e && !empty($e['lebensmittel']['geprueft']) ? $e['lebensmittel'] : null;
        if ($l) {
            $t = $l['zutaten'] !== '' ? self::absaetze($l['zutaten']) : '';
            $t .= '<p><strong>Allergene:</strong> ' . ($l['allergene'] ? esc_html(implode(', ', $l['allergene'])) : 'keine kennzeichnungspflichtigen Allergene als Zutat') . '</p>';
            if ($l['spuren']) { $t .= '<p><strong>Kann Spuren enthalten von:</strong> ' . esc_html(implode(', ', $l['spuren'])) . '</p>'; }
        } else {
            $t = '<p>Hier liegen noch keine geprüften Angaben vor. Bitte frage uns vor der Bestellung.</p>';
        }
        $h .= self::aufklappen('Zutaten und Allergene', $t);
        foreach (array('transport' => 'Transport', 'aufbewahrung' => 'Aufbewahrung', 'abholung' => 'Abholung und Bezahlung') as $k => $titel) { if (trim($a[$k]) !== '') { $h .= self::aufklappen($titel, self::absaetze($a[$k])); } }
        return $h . '</section>';
    }

    private static function absaetze($text) { return '<p>' . implode('</p><p>', array_map('esc_html', array_filter(preg_split('/\R+/', trim($text)), 'strlen'))) . '</p>'; }

    private static function aufklappen($titel, $html) { return '<details><summary>' . esc_html($titel) . '</summary><div>' . $html . '</div></details>'; }

    private static function termin_adresse() { return class_exists('OPW_Warenkorb') && method_exists('OPW_Warenkorb', 'eingeschaltet') && OPW_Warenkorb::eingeschaltet() ? WC_AJAX::get_endpoint('opw_uebersicht') : ''; }

    private static function groessenname($v) {
        $werte = array();
        foreach ($v->get_variation_attributes() as $k => $wert) { $t = strpos($k, 'attribute_pa_') === 0 ? get_term_by('slug', $wert, substr($k, 10)) : null; $werte[] = $t ? $t->name : $wert; }
        return implode(', ', $werte);
    }

    private static function dateien() {
        wp_enqueue_style('opa-katalog', plugins_url('katalog.css', __FILE__), array(), self::VERSION);
        wp_enqueue_script('opa-katalog', plugins_url('katalog.js', __FILE__), array('jquery', 'wc-add-to-cart'), self::VERSION, true);
    }

    private static function wege($kategorie) {
        $h = '<nav class="opk-wege" aria-label="Bestellen und Mieten">';
        foreach (self::WEGE as $k => $w) { $h .= '<a href="' . esc_url(home_url($w[1])) . '"' . ($k === $kategorie ? ' aria-current="page"' : '') . '>' . esc_html($w[0]) . '</a>'; }
        return $h . '</nav>';
    }

    private static function ausgeben($liste, $kategorie, $titel, $aktion = null, $stufe = 'h2') {
        self::dateien();
        $filter = false;
        $termin = self::termin_adresse();
        foreach ($liste as $p) { foreach ($p['groessen'] as $g) { $filter = $filter || $g['von']; } }
        $filter = $filter && (!$aktion || count($liste) > 3);                                // bei wenigen Aktionsartikeln hilft der Filter nicht
        ob_start();
        echo '<section class="opk" data-opk data-ziel="' . esc_url(WC_AJAX::get_endpoint('opk_hinzufuegen')) . '" data-korb="' . esc_url(wc_get_cart_url()) . '"' . ($termin !== '' ? ' data-termin="' . esc_url($termin) . '"' : '') . ($aktion ? ' data-aktion="' . (int) $aktion['id'] . '" data-opk-ende="' . self::aktion_ende($aktion) . '"' : '') . '>';
        if (!$aktion || $stufe === 'h1') { echo self::wege($kategorie); }
        if ($aktion) { echo self::aktion_kopf($aktion, $stufe); } elseif ($titel !== '') { echo '<h2 class="opk-titel">' . esc_html($titel) . '</h2>'; }
        $mit_feld = $termin !== '' && (!$aktion || $stufe === 'h1');
        if ($filter || $mit_feld) { echo '<div class="opk-filter">'; }
        if ($mit_feld) {
            echo '<div class="opk-feld" data-opk-termin hidden><label>Wunschtermin <span>(optional)</span><input type="date" data-opk-tag></label>'
                . '<button type="button" class="opk-neben" data-opk-tag-weg hidden>Termin löschen</button></div>';
        }
        if ($filter) {
            echo '<div class="opk-feld" data-opk-personenfeld hidden><label>Für wie viele Personen? <span>(optional)</span><input type="number" inputmode="numeric" min="1" max="500" data-opk-personen></label>'
                . '<button type="button" class="opk-neben" data-opk-zurueck hidden>Filter zurücksetzen</button></div>';
        }
        if ($filter || $mit_feld) { echo '</div>'; }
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
        echo '<p class="opk-passt" data-opk-passt hidden></p><p class="opk-frueh" data-opk-frueh hidden></p>';
        if (!$da) { echo '<p class="opk-aus">Zurzeit nicht verfügbar</p><a class="opk-neben" href="' . esc_url($p['link']) . '">Details ansehen</a>'; }
        else { echo '<a class="opk-knopf" href="' . esc_url($p['link']) . '"' . ($p['schnell'] ? ' data-opk-waehlen' : '') . ' aria-label="' . esc_attr($p['name'] . ' auswählen') . '">Auswählen</a>'; }
        echo '</div></li>';
    }

    private static function dialog() {
        static $n = 0;
        $n++;
        echo '<dialog class="opk-dialog" aria-labelledby="opk-dialog-titel' . $n . '"><form method="dialog" data-opk-formular>'
            . '<button type="button" class="opk-zu" data-opk-zu aria-label="Schließen">×</button><div class="opk-dialog-bild" data-opk-bild></div>'
            . '<div class="opk-dialog-text"><h3 id="opk-dialog-titel' . $n . '" tabindex="-1" data-opk-name></h3><fieldset data-opk-groessen><legend>Größe</legend><div></div></fieldset>'
            . '<p class="opk-klein" data-opk-hinweis hidden>Personenzahlen sind ungefähre Empfehlungen.</p>'
            . '<div class="opk-menge"><label for="opk-menge' . $n . '">Menge</label><button type="button" data-opk-schritt="-1" aria-label="Menge verringern">−</button>'
            . '<input id="opk-menge' . $n . '" type="number" inputmode="numeric" required data-opk-menge><button type="button" data-opk-schritt="1" aria-label="Menge erhöhen">+</button></div>'
            . '<p class="opk-klein"><span data-opk-terminsatz>Den Abholtermin wählst du an der Kasse.</span> Mögliche Mengenrabatte zeigt der Warenkorb.</p>'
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
        $zusatz = array();
        $aktion = isset($_POST['aktion']) ? absint($_POST['aktion']) : 0;
        if ($aktion) {
            $gueltig = false;
            $d = self::regeldaten();
            foreach ($d && isset($d['aktionen']) ? $d['aktionen'] : array() as $a) { $gueltig = $gueltig || ((int) $a['id'] === $aktion && self::aktion_lage($a) === 'läuft' && in_array($produkt, self::aktion_wp_ids($a), true)); }
            if (!$gueltig) { self::ablehnen(array('Diese Aktion ist nicht mehr gültig. Das Produkt findest du im normalen Sortiment.')); }
            $zusatz = array('opw_aktion' => $aktion);                                                                 // Fristen der Aktion prüft der Warenkorb
        }
        $vorher = wc_get_notices();
        wc_clear_notices();
        $ok = apply_filters('woocommerce_add_to_cart_validation', true, $produkt, (int) $menge, $variante ? $id : 0, $merkmale)
            && WC()->cart->add_to_cart($produkt, (int) $menge, $variante ? $id : 0, $merkmale, $zusatz);
        $fehler = array_map(function ($n) { return wp_strip_all_tags(is_array($n) ? $n['notice'] : $n); }, wc_get_notices('error'));
        wc_set_notices($vorher);
        if (!$ok) { self::ablehnen($fehler ? $fehler : array('Das Produkt konnte nicht in den Warenkorb gelegt werden.')); }
        do_action('woocommerce_ajax_added_to_cart', $produkt);
        WC_AJAX::get_refreshed_fragments();                                                                         // antwortet und beendet
    }

    private static function ablehnen($texte) { wp_send_json(array('fehler' => array_values($texte)), 200); }
}

OPK_Katalog::start();
