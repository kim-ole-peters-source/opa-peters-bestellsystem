<?php
/** Prüfstand für das Warenkorb-Plugin: nachgebautes WooCommerce, echte MariaDB für die Belegung (php -S). Nur künstliche Daten. */
$weg = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
$P = dirname(__DIR__) . '/wordpress/';
if (preg_match('~/(korb\.(css|js))$~', $weg, $m)) { header('Content-Type: ' . ($m[2] === 'css' ? 'text/css' : 'text/javascript')); readfile($P . 'opa-peters-warenkorb/' . $m[1]); exit; }
if (preg_match('~/(katalog\.(css|js))$~', $weg, $m)) { header('Content-Type: ' . ($m[2] === 'css' ? 'text/css' : 'text/javascript')); readfile($P . 'opa-peters-katalog/' . $m[1]); exit; }
if ($weg === '/bild.svg') { header('Content-Type: image/svg+xml'); echo '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80"><rect width="80" height="80" fill="#ecd9cf"/><ellipse cx="40" cy="42" rx="26" ry="16" fill="#c9455a"/></svg>'; exit; }
define('ABSPATH', __DIR__ . '/'); define('ARRAY_A', 'ARRAY_A'); define('MINUTE_IN_SECONDS', 60);
$ORDNER = getenv('ORDNER');
$TEST = json_decode(file_get_contents($ORDNER . '/lage.json'), true);
$HAKEN = array();
function add_action($h, $f, $p = 10, $n = 1) { global $HAKEN; $HAKEN[$h][$p][] = array($f, $n); return true; } function add_filter(...$a) { return add_action(...$a); }
function remove_action($h, $f, $p = 10) { global $HAKEN; foreach (isset($HAKEN[$h][$p]) ? $HAKEN[$h][$p] : array() as $i => $x) { if ($x[0] == $f) { unset($HAKEN[$h][$p][$i]); return true; } } return false; }
function apply_filters($h, $w, ...$r) { global $HAKEN; if (empty($HAKEN[$h])) { return $w; } ksort($HAKEN[$h]); foreach ($HAKEN[$h] as $l) { foreach ($l as $x) { $w = $x[0](...array_slice(array_merge(array($w), $r), 0, $x[1])); } } return $w; }
function __return_false() { return false; }
function do_action($h, ...$a) { global $HAKEN; if (empty($HAKEN[$h])) { return; } $bis = null; while (true) { ksort($HAKEN[$h]); $n = null; foreach (array_keys($HAKEN[$h]) as $p) { if ($bis === null || $p > $bis) { $n = $p; break; } } if ($n === null) { return; } $bis = $n; foreach ($HAKEN[$h][$n] as $x) { $x[0](...array_slice($a, 0, $x[1])); } } }    // wie WordPress: während des Laufs später Eingehängtes läuft mit
function register_activation_hook(...$a) {} function register_deactivation_hook(...$a) {} function add_submenu_page(...$a) {}
function esc_html($t) { return htmlspecialchars((string) $t, ENT_QUOTES); } function esc_attr($t) { return esc_html($t); } function esc_url($t) { return esc_html($t); }
function sanitize_text_field($t) { return trim(strip_tags($t)); } function wp_unslash($x) { return $x; } function wp_strip_all_tags($t) { return trim(strip_tags($t)); } function absint($x) { return abs((int) $x); }
function wp_generate_uuid4() { return bin2hex(random_bytes(16)); } function current_time($a, $g) { return gmdate('Y-m-d H:i:s'); } function nocache_headers() { header('Cache-Control: no-store'); }
function wp_send_json($d, $s = 200) { WC()->session->sichern(); http_response_code($s); header('Content-Type: application/json'); echo json_encode($d); exit; }
function current_user_can($r) { return isset($_COOKIE['verwalter']); } function plugins_url($f, $x) { return '/' . $f; } function wp_enqueue_style(...$a) {} function wp_enqueue_script(...$a) {}
function wc_get_checkout_url() { return '/kasse/'; } function wc_get_cart_url() { return '/warenkorb/'; } function is_checkout() { global $weg; return $weg === '/kasse/'; } function wp_get_attachment_image_url($id, $g) { return '/bild.svg'; }
class WP_Error { public $e = array(); function __construct($c = '', $m = '', $d = null) { if ($c) { $this->add($c, $m); } } function add($c, $m) { $this->e[] = array($c, $m); } function has_errors() { return (bool) $this->e; } function get_error_code() { return $this->e ? $this->e[0][0] : ''; } function get_error_message() { return $this->e[0][1]; } }
function is_wp_error($x) { return $x instanceof WP_Error; }
class DB {
    public $prefix = 't_', $c;
    function __construct() { mysqli_report(MYSQLI_REPORT_OFF); $this->c = new mysqli('localhost', 'root', '', 'opw', 0, getenv('SOCKET')); $this->c->set_charset('utf8mb4'); }
    function prepare($s, ...$a) { $i = 0; return preg_replace_callback('/%[sd]/', function ($m) use (&$i, $a) { $v = $a[$i++]; return $m[0] === '%d' ? (string) (int) $v : "'" . $this->c->real_escape_string((string) $v) . "'"; }, $s); }
    private function q($s) { $r = $this->c->query($s); if ($r === false && $this->c->errno === 1213) { file_put_contents(getenv('ORDNER') . '/verklemmt', 'x', FILE_APPEND); } return $r; }                     // wie WordPress: Fehler ergeben leere Ergebnisse, keinen Abbruch
    function query($s) { return $this->q($s) ? $this->c->affected_rows : false; }
    function get_results($s, $a = null) { $r = $this->q($s); return $r ? $r->fetch_all(MYSQLI_ASSOC) : array(); } function get_col($s) { $r = $this->q($s); return $r ? array_column($r->fetch_all(), 0) : array(); }
    function get_var($s) { $r = $this->q($s); $r = $r ? $r->fetch_row() : null; return $r ? $r[0] : null; }
    private function w($v) { return $v === null ? 'NULL' : "'" . $this->c->real_escape_string((string) $v) . "'"; }
    function insert($t, $w, $f = null) { return $this->query("INSERT INTO $t (" . implode(',', array_keys($w)) . ') VALUES (' . implode(',', array_map(array($this, 'w'), $w)) . ')') > 0; }
    private function wo($w) { $r = array(); foreach ($w as $k => $v) { $r[] = "$k=" . $this->w($v); } return $r; }
    function update($t, $n, $w, $a = null, $b = null) { return $this->query("UPDATE $t SET " . implode(',', $this->wo($n)) . ' WHERE ' . implode(' AND ', $this->wo($w))); }
    function delete($t, $w, $f = null) { return $this->query("DELETE FROM $t WHERE " . implode(' AND ', $this->wo($w))); }
}
$wpdb = new DB();
function get_option($k, $d = false) { global $wpdb, $TEST; if (array_key_exists($k, $TEST['optionen'])) { return $TEST['optionen'][$k]; } $v = $wpdb->get_var($wpdb->prepare('SELECT v FROM t_optionen WHERE k=%s', $k)); return $v === null ? $d : $v; }
function update_option($k, $v, $a = null) { global $wpdb; $wpdb->query($wpdb->prepare('REPLACE INTO t_optionen VALUES (%s,%s)', $k, $v)); }

/** Nachbildung der vorhandenen Belegungsklasse des Reservierungssystems 2.0.0 (gleiche Tabelle, gleiche Abfragen, gleiche Sperren). */
final class OPR2_Capacity {
    static function table() { global $wpdb; return $wpdb->prefix . 'opr2_allocations'; }
    static function normalized_limit($v) { return max(1, min(1000000, absint($v))); }
    static function allocate($scope, $resource_id, $date, $quantity, $capacity, $token, $status = 'pending', $reservation_id = 0, $order_id = 0) {
        global $wpdb;
        $quantity = max(1, absint($quantity)); $capacity = self::normalized_limit($capacity);
        if ($quantity > $capacity) { return new WP_Error('opr2_capacity', 'Die gewünschte Menge übersteigt den Tagesbestand.'); }
        $lock = 'opr2:' . md5($scope . '|' . $resource_id . '|' . $date);
        if ((int) $wpdb->get_var($wpdb->prepare('SELECT GET_LOCK(%s, 8)', $lock)) !== 1) { return new WP_Error('opr2_busy', 'Die Verfügbarkeit wird gerade aktualisiert.'); }
        $t = self::table();
        try {
            $wpdb->query('START TRANSACTION'); self::cleanup();
            if ($status === 'pending') { $wpdb->query($wpdb->prepare("DELETE FROM $t WHERE token=%s AND status='pending' AND scope=%s AND resource_id=%d AND booking_date=%s", $token, $scope, $resource_id, $date)); }
            $used = array_fill_keys(array_map('intval', $wpdb->get_col($wpdb->prepare("SELECT slot_no FROM $t WHERE scope=%s AND resource_id=%d AND booking_date=%s AND status IN ('pending','confirmed') AND (status='confirmed' OR expires_at > UTC_TIMESTAMP()) FOR UPDATE", $scope, $resource_id, $date))), true);
            if (count($used) + $quantity > $capacity) { $wpdb->query('ROLLBACK'); return new WP_Error('opr2_sold_out', 'Für diesen Tag ist die gewünschte Menge nicht mehr verfügbar.'); }
            for ($slot = 1, $n = 0; $slot <= $capacity && $n < $quantity; $slot++) {
                if (isset($used[$slot])) { continue; }
                if (!$wpdb->insert($t, array('scope' => $scope, 'resource_id' => $resource_id, 'booking_date' => $date, 'slot_no' => $slot, 'token' => $token, 'reservation_id' => $reservation_id ?: null, 'order_id' => $order_id ?: null, 'status' => $status,
                    'expires_at' => $status === 'pending' ? gmdate('Y-m-d H:i:s', time() + 1200) : null, 'created_at' => gmdate('Y-m-d H:i:s')))) { $wpdb->query('ROLLBACK'); return new WP_Error('opr2_database', 'Der Tagesbestand konnte nicht reserviert werden.'); }
                $n++;
            }
            $wpdb->query('COMMIT');
            return true;
        } finally { $wpdb->get_var($wpdb->prepare('SELECT RELEASE_LOCK(%s)', $lock)); }
    }
    static function confirm_token($token, $order_id) { global $wpdb, $TEST; if (!empty($TEST['stoerung'])) { $wpdb->query("DELETE FROM t_opr2_allocations WHERE status='pending' LIMIT 1"); } return $wpdb->update(self::table(), array('status' => 'confirmed', 'order_id' => absint($order_id), 'expires_at' => null), array('token' => $token, 'status' => 'pending')); }
    static function cancel_order($id) { global $wpdb; return $wpdb->delete(self::table(), array('order_id' => absint($id))); }
    static function release_token($t) { global $wpdb; return $wpdb->delete(self::table(), array('token' => $t, 'status' => 'pending')); }
    static function cleanup() { global $wpdb; $wpdb->query("DELETE FROM t_opr2_allocations WHERE status='pending' AND expires_at <= UTC_TIMESTAMP()"); }
}
/** Das vorhandene Kassenfeld: Es darf nicht zusätzlich laufen, wenn der neue Warenkorb eingeschaltet ist. */
final class OPR2_Plugin {
    private static $i; static function instance() { return self::$i ?: self::$i = new self(); }
    private function __construct() { add_action('woocommerce_after_order_notes', array($this, 'checkout_pickup_field')); add_action('woocommerce_after_checkout_validation', array($this, 'validate_checkout'), 20, 2); add_action('woocommerce_checkout_create_order', array($this, 'save_pickup_date'), 20, 2); add_action('woocommerce_checkout_order_processed', array($this, 'confirm_woo_capacity'), 20, 3); }
    function checkout_pickup_field() { echo 'ALTES FELD'; } function validate_checkout($d, $e) { $e->add('alt', 'ALTE PRUEFUNG'); } function save_pickup_date() {} function confirm_woo_capacity() {}
}
OPR2_Plugin::instance();
class OPBM_Central_Booking { static function settings() { global $TEST; return array('product_blocked' => $TEST['wp_sperren']); } static function checkout_field() { echo 'ALTES FELD'; } static function checkout_validate($d, $e) { $e->add('alt', 'ALTE PRUEFUNG'); } }
remove_action('woocommerce_after_order_notes', array(OPR2_Plugin::instance(), 'checkout_pickup_field')); remove_action('woocommerce_after_checkout_validation', array(OPR2_Plugin::instance(), 'validate_checkout'), 20);    // wie im echten Shop
add_action('woocommerce_after_order_notes', array('OPBM_Central_Booking', 'checkout_field')); add_action('woocommerce_after_checkout_validation', array('OPBM_Central_Booking', 'checkout_validate'), 20, 2);
class OPSA_Abgleich { static function regeln() { global $TEST; return $TEST['daten'] ? array('revision' => 5, 'geholt' => time() - $TEST['alter'], 'daten' => $TEST['daten']) : null; } }

class Produkt {
    public $id, $typ, $d, $kinder = array(), $eltern = 0;
    function __construct($id, $typ, $d) { $this->id = $id; $this->typ = $typ; $this->d = $d + array('kaufbar' => true, 'attr' => array(), 'max' => -1); }
    function get_id() { return $this->id; } function is_type($t) { return $this->typ === $t; } function get_children() { return $this->kinder; } function get_parent_id() { return $this->eltern; } function get_name() { return $this->d['name']; }
    function is_purchasable() { return $this->d['kaufbar']; } function is_in_stock() { return true; } function get_variation_attributes() { return $this->d['attr']; } function get_max_purchase_quantity() { return $this->d['max']; } function get_permalink() { return '/produkt/' . $this->id; } function get_image_id() { return 1; } function get_status() { return 'publish'; } function is_visible() { return true; } function get_min_purchase_quantity() { return 1; } function get_image($g, $a) { return '<img src="/bild.svg" alt="">'; }
}
$W = array(500 => new Produkt(500, 'variable', array('name' => 'Waldbeere – Nougat')), 510 => new Produkt(510, 'variable', array('name' => 'Baklava &amp; &lt;Nuss&gt;')), 600 => new Produkt(600, 'simple', array('name' => 'Mix-Box 24', 'preis' => 45)), 700 => new Produkt(700, 'simple', array('name' => 'Unbekannt', 'preis' => 9)));
foreach (array(500, 510) as $e) { foreach (array('15 cm' => 35, '20 cm' => 45, '25 cm' => 55) as $g => $pr) { $v = $e * 10 + count($W[$e]->kinder) + 1; $W[$v] = new Produkt($v, 'variation', array('name' => $W[$e]->d['name'] . ' - ' . $g, 'preis' => $pr, 'attr' => array('attribute_groesse' => $g))); $W[$v]->eltern = $e; $W[$e]->kinder[] = $v; } }
function wc_get_product($id) { global $W; return isset($W[$id]) ? $W[$id] : false; } function wc_get_price_to_display($p) { return $p->d['preis']; } function wc_get_formatted_variation($v, $a, $b) { return implode(', ', $v->d['attr']); }
function wc_get_cart_item_data_hash($p) { return md5($p->id); } function wc_clear_notices() {} function wc_get_notices($t) { return array(); }
class Sitzung {
    public $d, $f; function __construct() { global $ORDNER; $id = isset($_COOKIE['s']) ? preg_replace('/\W/', '', $_COOKIE['s']) : bin2hex(random_bytes(8)); setcookie('s', $id, 0, '/'); $this->f = "$ORDNER/s_$id"; $this->d = is_file($this->f) ? json_decode(file_get_contents($this->f), true) : array('korb' => array()); }
    function get($k) { return isset($this->d[$k]) ? $this->d[$k] : null; } function set($k, $v) { $this->d[$k] = $v; }
    private $keks = false; function set_customer_session_cookie($an) { $this->keks = $an; }
    function sichern() { if (!WC()->cart->cart_contents && !$this->keks && !is_file($this->f)) { return; }           // wie WooCommerce: ohne Warenkorb merkt sich die Sitzung nichts
        $n = $this->f . '.' . getmypid(); file_put_contents($n, json_encode($this->d)); rename($n, $this->f); }
}
class Korb {
    public $cart_contents = array(), $fees = array();
    function get_cart() { return $this->cart_contents; } function get_fees() { return $this->fees; }
    function generate_cart_id($p, $v, $a, $z) { ksort($z); return md5(json_encode(array($p, $v, $a, $z))); }
    function add_to_cart($p, $m, $v = 0, $a = array(), $z = array()) { if (isset($_GET['a'])) { $z['opw_aktion'] = (int) $_GET['a']; } $z = apply_filters('woocommerce_add_cart_item_data', $z, $p, $v, $m); $k = $this->generate_cart_id($p, $v, $a, $z); if (isset($this->cart_contents[$k])) { $this->cart_contents[$k]['quantity'] += $m; } else { $this->cart_contents[$k] = $z + array('key' => $k, 'product_id' => $p, 'variation_id' => $v, 'variation' => $a, 'quantity' => $m, 'data' => wc_get_product($v ?: $p)); } $this->calculate_totals(); return $k; }
    function remove_cart_item($k) { unset($this->cart_contents[$k]); $this->calculate_totals(); }
    function set_session() { WC()->session->d['korb'] = array_map(function ($p) { unset($p['data']); return $p; }, $this->cart_contents); }      // wie WooCommerce: der Korb wird nur beim Neuberechnen gemerkt
    function add_fee($n, $b, $s) { $this->fees[] = (object) array('name' => $n, 'amount' => $b, 'total' => 0, 'tax' => 0); }
    function calculate_totals() { $this->fees = array(); foreach ($this->cart_contents as &$p) { $b = $p['data']->d['preis'] * $p['quantity']; $p['line_subtotal'] = $b / 1.07; $p['line_subtotal_tax'] = $b - $b / 1.07; } unset($p); do_action('woocommerce_cart_calculate_fees', $this); foreach ($this->fees as $f) { $f->total = round($f->amount, 4); $f->tax = round($f->total * .07, 4); } $this->set_session(); }
    function get_total($c) { $s = 0; foreach ($this->cart_contents as $p) { $s += $p['line_subtotal'] + $p['line_subtotal_tax']; } foreach ($this->fees as $f) { $s += $f->total + $f->tax; } return round($s, 2); }
}
class WC_AJAX { static function get_endpoint($n) { return '/?wc-ajax=' . $n; } }
function WC() { static $w; if (!$w) { $w = (object) array('session' => null, 'cart' => null); $w->session = new Sitzung(); $w->cart = new Korb(); foreach ($w->session->d['korb'] as $k => $p) { $p['data'] = wc_get_product($p['variation_id'] ?: $p['product_id']); $w->cart->cart_contents[$k] = $p; } } return $w; }
class Metas { public $m = array(), $notiz = ''; function update_meta_data($k, $v) { $this->m[$k] = $v; } function add_meta_data($k, $v, $u) { $this->m[$k] = $v; } function add_order_note($t) { $this->notiz = $t; } }

require $P . 'opa-peters-shopabgleich/regeln.php'; require $P . 'opa-peters-warenkorb/opa-peters-warenkorb.php';
// Wie WC_Form_Handler::add_to_cart_action: wp_loaded 20, Prüfung, Hinzufügen, Meldung für die nächste Ausgabe
$MELDUNG = '';
add_action('wp_loaded', function () {
    global $MELDUNG;
    if (!isset($_REQUEST['add-to-cart'])) { return; }
    file_put_contents($GLOBALS['ORDNER'] . '/formular', isset($_POST['opw_direkt']) ? 'd' : 'n', FILE_APPEND);
    if ((int) $_REQUEST['add-to-cart'] === 700) { $MELDUNG = '<ul class="woocommerce-error"><li>Bitte Sorte wählen.</li></ul>'; return; }
    $v = isset($_REQUEST['variation_id']) ? (int) $_REQUEST['variation_id'] : 0;
    WC()->cart->add_to_cart((int) $_REQUEST['add-to-cart'], (int) $_REQUEST['quantity'], $v, $v ? wc_get_product($v)->d['attr'] : array()); do_action('woocommerce_add_to_cart');
    $MELDUNG = '<div class="woocommerce-message">Wurde deinem Warenkorb hinzugefügt. <a href="' . wc_get_cart_url() . '">Warenkorb anzeigen</a></div>';
    if (apply_filters('woocommerce_add_to_cart_redirect', '')) { WC()->session->sichern(); header('Location: /formular?gemeldet=1'); exit; }
}, 20);
add_filter('woocommerce_add_to_cart_redirect', function () { return '/formular'; });    // wie ein vorhandener Baustein der Webseite: nach dem Einlegen zurück zur vorigen Seite
if (isset($_GET['gemeldet'])) { $MELDUNG = '<div class="woocommerce-message">Wurde deinem Warenkorb hinzugefügt. <a href="' . wc_get_cart_url() . '">Warenkorb anzeigen</a></div>'; }
WC(); do_action('wp_loaded');
if (isset($_GET['wc-ajax'])) { usleep((int) (isset($TEST['bremse']) ? $TEST['bremse'] : 0)); do_action('wc_ajax_' . $_GET['wc-ajax']); exit; }
if ($weg === '/rein') { WC()->cart->add_to_cart((int) $_GET['p'], (int) $_GET['m'], isset($_GET['v']) ? (int) $_GET['v'] : 0, isset($_GET['v']) ? wc_get_product((int) $_GET['v'])->d['attr'] : array()); wp_send_json(array('ok' => 1)); }
if (strpos($weg, '/uebersicht') === 0) {                                                                           // echte Produktübersicht zusammen mit dem echten Warenkorb
    function add_shortcode(...$a) {} function shortcode_atts($s, $w, $n) { return array_merge($s, $w); } function sanitize_title($t) { return $t; } function home_url($p) { return $p; } function wp_json_encode($x) { return json_encode($x); } function get_term_by(...$a) { return null; }
    function wc_get_products($a) { global $W; return array($W[500], $W[510], $W[600], $W[700]); }
    require $P . 'opa-peters-katalog/opa-peters-katalog.php';
    echo '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Prüfseite</title><link rel="stylesheet" href="/katalog.css"><link rel="stylesheet" href="/korb.css"><style>body{margin:0;padding:20px;font-family:sans-serif;background:#faf9f7}</style><a href="/warenkorb/">Warenkorb (<span data-opw-anzahl>0</span>)</a>';
    function get_the_ID() { return isset($_GET['p']) ? (int) $_GET['p'] : 0; }
    if ($weg === '/uebersicht-produkt') { echo '<h1>Produkt</h1>' . OPK_Katalog::produktinfo(array('transport' => 'In der Kühltasche <b>transportieren</b>.')) . '<i>' . strlen(OPK_Katalog::produktinfo(array('produkt' => '999'))) . '</i>'; do_action('wp_footer'); echo '<script src="/katalog.js"></script><script src="/korb.js"></script>'; WC()->session->sichern(); exit; }
    if ($weg === '/uebersicht-aktion') { echo OPK_Katalog::aktionen_kurzbefehl(array('platz' => 'kategorie')); }
    echo OPK_Katalog::kurzbefehl(array('titel' => 'Unser Eis')); do_action('wp_footer'); echo '<script src="/katalog.js"></script><script src="/korb.js"></script>'; WC()->session->sichern(); exit;
}
if ($weg === '/api') { $a = new class { function get_method() { return 'POST'; } function get_route() { return '/wc/store/v1/checkout'; } }; wp_send_json(array('gesperrt' => is_wp_error(apply_filters('rest_pre_dispatch', null, null, $a)))); }
if ($weg === '/storno') { wp_send_json(array('frei' => OPR2_Capacity::cancel_order($_GET['id']))); }
if ($weg === '/bestellen') {                                                                                      // Ablauf wie WC_Checkout::process_checkout
    if (!WC()->cart->get_cart()) { wp_send_json(array('fehler' => array('Leerer Warenkorb'))); }                   // prüft WooCommerce selbst als Erstes
    $fehler = new WP_Error(); do_action('woocommerce_checkout_process'); do_action('woocommerce_after_checkout_validation', array(), $fehler);
    if ($fehler->has_errors()) { wp_send_json(array('fehler' => array_column($fehler->e, 1))); }
    usleep((int) (isset($TEST['bremse']) ? $TEST['bremse'] : 0));
    $b = new Metas(); do_action('woocommerce_checkout_create_order', $b, array()); $pos = array();
    foreach (WC()->cart->get_cart() as $k => $p) { $i = new Metas(); do_action('woocommerce_checkout_create_order_line_item', $i, $k, $p, $b); $pos[] = $i->m; }
    $wpdb->query("INSERT INTO t_bestellungen (stand) VALUES ('offen')"); $id = $wpdb->c->insert_id;
    try { do_action('woocommerce_checkout_order_processed', $id, array(), $b); } catch (Exception $e) { wp_send_json(array('fehler' => array($e->getMessage()), 'notiz' => $b->notiz)); }
    $wpdb->query("UPDATE t_bestellungen SET stand='bestaetigt' WHERE id=$id");
    WC()->cart->cart_contents = array(); WC()->cart->set_session(); wp_send_json(array('bestellung' => $id, 'kopf' => $b->m, 'positionen' => $pos, 'feld' => $_POST['opr2_pickup_date']));
}
echo '<!doctype html><html lang="de"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Prüfseite</title><link rel="stylesheet" href="/korb.css"><style>body{margin:0;padding:20px;font-family:sans-serif;background:#faf9f7;min-height:1500px}</style><h1>Shop</h1><a href="/warenkorb/">Warenkorb (<span data-opw-anzahl>0</span>)</a>';
if ($weg === '/formular') {
    echo '<div id="meldung">' . $MELDUNG . '</div><form method="post" class="cart" id="sorte"><input type="hidden" name="add-to-cart" value="500"><input type="hidden" name="variation_id" value="5002"><input name="quantity" value="1"><button type="submit">Sorte</button></form>'
        . '<form method="post" class="cart" id="einfach"><input name="quantity" value="2"><button type="submit" name="add-to-cart" value="600">Einfach</button></form><form method="post" id="fehler"><input name="quantity" value="1"><button type="submit" name="add-to-cart" value="700">Fehler</button></form>'
        . '<a href="/formular?add-to-cart=600&quantity=1">Link</a><a href="/formular?add-to-cart=700&quantity=1">Fehlerlink</a>';
}
if ($weg === '/kasse/') { do_action('woocommerce_after_order_notes'); }
do_action('wp_footer'); echo '<script src="/korb.js"></script>'; WC()->session->sichern();
