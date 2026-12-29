<?php
/** Prüfseite für das Katalog-Plugin mit nachgebautem WooCommerce (php -S). Nur künstliche Daten. Aufruf durch wordpress_katalog_test.py */
$weg = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$D = dirname(__DIR__) . '/wordpress/opa-peters-katalog/';
if (preg_match('~/(katalog\.(css|js))$~', $weg, $m)) { header('Content-Type: ' . ($m[2] === 'css' ? 'text/css' : 'text/javascript')); readfile($D . $m[1]); exit; }
if ($weg === '/bild.svg') { header('Content-Type: image/svg+xml'); echo '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300"><rect width="400" height="300" fill="#ecd9cf"/><ellipse cx="200" cy="170" rx="120" ry="60" fill="#8c5a4a"/><ellipse cx="200" cy="140" rx="120" ry="45" fill="#c9455a"/></svg>'; exit; }
define('ABSPATH', __DIR__ . '/');
define('SPEICHER', getenv('KORB'));
function sanitize_textarea_field($t) { return strip_tags($t); } function esc_textarea($t) { return esc_html($t); } function add_shortcode(...$a) {} function add_action(...$a) {} function do_action(...$a) {}
function shortcode_atts($s, $w, $n) { return array_merge($s, array_intersect_key($w, $s)); }
function esc_html($t) { return htmlspecialchars((string) $t, ENT_QUOTES); } function esc_attr($t) { return esc_html($t); } function esc_url($t) { return esc_html($t); }
function sanitize_title($t) { return preg_replace('/[^a-z0-9-]/', '', strtolower($t)); } function wp_json_encode($x) { return json_encode($x); } function absint($x) { return abs((int) $x); }
function wp_unslash($x) { return $x; } function wp_strip_all_tags($t) { return trim(strip_tags($t)); } function home_url($p) { return $p; } function plugins_url($f, $x) { return '/' . $f; }
function wp_enqueue_style(...$a) {} function wp_enqueue_script(...$a) {} function wc_get_cart_url() { return '/warenkorb/'; }
function wp_send_json($d, $s = 200) { header('Content-Type: application/json'); echo json_encode($d); exit; }
function get_term_by($f, $slug, $tax) { return (object) array('name' => str_replace('-', ' ', $slug)); }
function wc_get_price_to_display($o) { return $o->d['preis']; }
$HINWEISE = array(array('notice' => 'alter Hinweis'));
function wc_get_notices($t = '') { global $HINWEISE; return $HINWEISE; } function wc_clear_notices() { global $HINWEISE; $HINWEISE = array(); } function wc_set_notices($n) { global $HINWEISE; $HINWEISE = $n; }
function apply_filters($n, $w, $produkt, $menge, ...$r) { global $HINWEISE; if ($produkt === 500 && $menge > 3) { $HINWEISE[] = array('notice' => 'Höchstens <b>3</b> Stück an diesem Tag.'); return false; } return $w; }
class P {
    public $id, $typ, $d, $kinder = array(), $eltern = 0;
    function __construct($id, $typ, $d) { $this->id = $id; $this->typ = $typ; $this->d = $d + array('name' => '', 'preis' => 0, 'status' => 'publish', 'sichtbar' => true, 'kaufbar' => true, 'da' => true, 'attr' => array(), 'max' => -1, 'kat' => ''); }
    function get_id() { return $this->id; } function is_type($t) { return $this->typ === $t; } function get_children() { return $this->kinder; } function get_parent_id() { return $this->eltern; }
    function get_name() { return $this->d['name']; } function get_status() { return $this->d['status']; } function is_visible() { return $this->d['sichtbar']; } function is_purchasable() { return $this->d['kaufbar']; } function is_in_stock() { return $this->d['da']; }
    function get_variation_attributes() { return $this->d['attr']; } function get_permalink() { return '/produkt/' . $this->id . '/'; } function get_min_purchase_quantity() { return 1; } function get_max_purchase_quantity() { return $this->d['max']; }
    function get_image($g, $a) { $b = getenv('BILDER') ? '/foto/' . ($this->id % 3) : '/bild.svg'; return '<img src="' . $b . '" alt="" width="400" height="300" loading="' . $a['loading'] . '">'; }
}
$W = array(); $PERSONEN = array('15-cm' => array(4, 6), '20-cm' => array(8, 12), '25-cm' => array(12, 16));
function torte($id, $name, $d = array(), $gr = array('15-cm' => 35, '20-cm' => 45, '25-cm' => 55)) {
    global $W;
    $W[$id] = new P($id, 'variable', $d + array('name' => $name, 'kat' => 'eistorten'));
    $i = 0;
    foreach ($gr as $g => $preis) { $v = $id * 10 + (++$i); $W[$v] = new P($v, 'variation', array('preis' => $preis, 'attr' => array('attribute_pa_groesse' => $g))); $W[$v]->eltern = $id; $W[$id]->kinder[] = $v; }
}
$sorten = array('Waldbeere – Nougat', 'Baklava', 'Himbeere – Weiße Schokolade', 'Vanille Erdbeere', 'Schoko-Kirsch', 'Pistazie', 'Mango <Maracuja> & "Kokos"', 'Haselnuss', 'Zitrone', 'Joghurt-Heidelbeere', 'Straciatella', 'Karamell', 'Walnuss', 'Mohn');
foreach ($sorten as $i => $s) { torte(500 + $i, $s); }
$W[5012]->d['da'] = false; $W[5011]->d['max'] = 2;
torte(520, 'Weihnachtstorte', array('kaufbar' => false)); torte(521, 'Versteckt', array('sichtbar' => false)); torte(522, 'Hochzeitstorte'); torte(523, 'Beliebige Größe', array(), array('' => 40));
torte(524, 'Ausverkauft'); foreach ($W[524]->kinder as $v) { $W[$v]->d['da'] = false; }
$W[600] = new P(600, 'simple', array('name' => 'Mix-Box 24', 'preis' => 45, 'kat' => 'eispralinen'));
function wc_get_product($id) { global $W; return isset($W[$id]) ? $W[$id] : false; }
function wc_get_products($a) { global $W; $l = array_values(array_filter($W, function ($p) use ($a) { return $p->d['kat'] === $a['category'][0]; })); return array_merge($l, array_slice($l, 0, 1)); }     // eine Dublette
class OPSA_Abgleich {
    static function regeln() {
        global $W, $PERSONEN;
        if (isset($_GET['ohne'])) { return null; }
        $l = array();
        foreach ($W as $p) { if ($p->typ === 'variable') { $v = array(); foreach ($p->kinder as $k) { $g = $W[$k]->d['attr']['attribute_pa_groesse']; if (isset($PERSONEN[$g]) && $p->id !== 503) { $v[] = array('wp_id' => $k, 'personen_von' => $PERSONEN[$g][0], 'personen_bis' => $PERSONEN[$g][1]); } } $l[] = array('id' => $p->id - 499, 'art' => 'torte', 'wp_id' => $p->id, 'uebernehmen' => true, 'personen_von' => null, 'personen_bis' => null, 'varianten' => $v); } }
        $l[] = array('id' => 101, 'art' => 'praline', 'wp_id' => 600, 'uebernehmen' => true, 'personen_von' => null, 'personen_bis' => null, 'varianten' => array());
        $z = function ($n) { return (new DateTimeImmutable($n, new DateTimeZone('Europe/Berlin')))->format('Y-m-d\TH:i'); };
        $a = function ($id, $slug, $von, $bis, $plaetze, $produkte) use ($z) { return array('id' => $id, 'slug' => $slug, 'name' => 'Valentin <3 ' . $id, 'beschreibung' => "Für zwei.\nNur kurze Zeit.", 'bild_url' => '/bild.svg', 'bild_alt' => 'Herz', 'von' => $z($von), 'bis' => $z($bis),
            'abhol_von' => '2027-02-12', 'abhol_bis' => '2027-02-14', 'vorlauf_tage' => null, 'uhrzeit' => '', 'plaetze' => $plaetze, 'produkte' => $produkte); };
        $p = isset($_COOKIE['plaetze']) ? explode('-', $_COOKIE['plaetze']) : array('kategorie', 'start', 'seite');
        return array('daten' => array('produkte' => $l, 'aktionen' => array($a(1, 'valentin', '-1 day', '+1 day', $p, array(3, 1, 21, 101)), $a(2, 'vorbei', '-2 days', '-1 minute', $p, array(1)), $a(3, 'kommt', '+1 hour', '+2 days', $p, array(1)), $a(4, 'saison', '-1 day', '+1 day', $p, array(21)))));
    }
}
class WC_AJAX { static function get_endpoint($n) { return '/?wc-ajax=' . $n; } static function get_refreshed_fragments() { wp_send_json(array('fragments' => array('a' => 'b'), 'cart_hash' => 'x')); } }
class Korb { function add_to_cart($p, $m, $v, $a, $z = array()) { file_put_contents(SPEICHER, json_encode($z ? array($p, $m, $v, $a, $z) : array($p, $m, $v, $a)) . "\n", FILE_APPEND); return 'k'; } }
function WC() { return (object) array('cart' => new Korb()); }
require $D . 'opa-peters-katalog.php';
if (preg_match('~^/foto/(\d)~', $weg, $m)) { $f = array('baklava.png', 'himbeer.png', 'waldbeere.webp'); header('Content-Type: image/' . pathinfo($f[$m[1]], PATHINFO_EXTENSION)); readfile(getenv('BILDER') . '/' . $f[$m[1]]); exit; }
if (isset($_GET['wc-ajax'])) { if (isset($_COOKIE['langsam'])) { usleep(400000); } OPK_Katalog::hinzufuegen(); }
if (preg_match('~^/neu/(shop|start|produkt)/(\d*)$~', $weg, $m)) {          // Shopseite, Startseite und Produktseite mit den Einstellungen aus ?e=JSON; angemeldet mit ?v=1
    $EIN = OPK_Katalog::bereinigt(json_decode(isset($_GET['e']) ? $_GET['e'] : '{}', true)); $ID = (int) $m[2]; $ART = $m[1];
    function get_option($n, $v = null) { global $EIN; return $EIN; } function current_user_can($r) { return isset($_GET['v']); } 
    function is_shop() { global $ART; return $ART === 'shop'; } function is_search() { return isset($_GET['s']); } function is_paged() { return false; } function is_admin() { return false; } function is_checkout() { return isset($_GET['kasse']); }
    function get_the_ID() { global $ID; return $ID; } function get_post_field($f, $i) { return isset($_GET['schon']) ? '[opa_produktinfo]' : ''; } function has_shortcode($t, $n) { return strpos($t, '[' . $n) !== false; } function has_term($k, $x, $i) { global $W; return $W[$i]->d['kat'] === $k; }
    function wp_get_attachment_image($i, $g, $x, $a) { return '<img src="/bild.svg" alt="" width="400" height="300">'; }
    function get_header() { echo '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Neu</title><link rel="stylesheet" href="/katalog.css"><style>body{margin:0;font-family:sans-serif}</style><body>'; } function get_footer() { OPK_Katalog::leiste(); echo '<script src="/katalog.js"></script>'; }
    if ($ART === 'shop') { OPK_Katalog::shopseite(); }
    get_header(); echo '<main id="bisher">';
    if ($ART === 'start') { echo OPK_Katalog::direktwahl(array('bild_eistorten' => '7', 'bild_eispralinen' => '8', 'ki' => 'eispralinen')); }
    if ($ART === 'produkt') { OPK_Katalog::produktseite(); }
    echo '</main>'; get_footer(); exit;
}
if (preg_match('~^/aktion/~', $weg)) {
    function is_404() { return true; } function status_header($s) { http_response_code($s); } function nocache_headers() { header('Cache-Control: no-store'); } $wp_query = new stdClass();
    function add_filter($h, $f, $p) { if ($h === 'wp_robots') { header('X-Robots: ' . json_encode($f(array()))); } }
    function get_header() { echo '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><link rel="stylesheet" href="/katalog.css"><style>body{margin:0;font-family:sans-serif}</style>'; } function get_footer() { echo '<script src="/katalog.js"></script>'; }
    OPK_Katalog::aktionsseite(); http_response_code(404); echo 'NICHT GEFUNDEN'; exit;
}
$k = isset($_GET['kategorie']) ? $_GET['kategorie'] : 'eistorten';
echo '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Prüfseite</title><link rel="stylesheet" href="/katalog.css"><style>body{margin:0;padding:20px;background:#faf9f7;font-family:sans-serif}</style><body><main style="max-width:1180px;margin:auto"><h1>Bestellen &amp; Mieten</h1>';
if (isset($_GET['platz'])) { echo OPK_Katalog::aktionen_kurzbefehl(array('platz' => $_GET['platz'])); }
if (!isset($_GET['nur'])) echo OPK_Katalog::kurzbefehl(array('kategorie' => $k, 'titel' => $k === 'eistorten' ? 'Unsere Eistorten' : 'Unsere Eispralinen', 'schnell' => $k === 'eistorten' ? '1' : '0', 'ausser' => '522'));
echo '</main><script src="/katalog.js"></script>';
