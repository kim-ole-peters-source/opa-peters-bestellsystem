<?php
/** Prüfstand für das Plugin „Bestelllink“ (php -S): nachgebautes WooCommerce, Stand aus einer echten Wegwerf-Zentrale. Nur künstliche Daten. */
$weg = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if ($weg === '/bild.svg') { header('Content-Type: image/svg+xml'); echo '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 80 80"><rect width="80" height="80" fill="#ecd9cf"/><ellipse cx="40" cy="42" rx="26" ry="16" fill="#c9455a"/></svg>'; exit; }
define('ABSPATH', __DIR__ . '/'); define('OPA_PETERS_WEBSHOP_SECRET', getenv('GEHEIM'));
$O = getenv('ORDNER'); $L = json_decode(file_get_contents("$O/lage.json"), true);
define('OPA_PETERS_ZENTRALE', !empty($L['zentrale_aus']) ? 'http://127.0.0.1:9' : getenv('BASIS'));
$HAKEN = array();
function add_action($h, $f, $p = 10, $n = 1) { global $HAKEN; $HAKEN[$h][] = array($f, $n); } function add_filter(...$a) { add_action(...$a); } function haken($h, ...$a) { global $HAKEN; foreach (isset($HAKEN[$h]) ? $HAKEN[$h] : array() as $x) { $x[0](...array_slice($a, 0, $x[1])); } }
function get_option($k, $d = false) { global $L; return array_key_exists($k, $L['optionen']) ? $L['optionen'][$k] : $d; }
function get_transient($k) { global $O; $f = "$O/t_$k"; return is_file($f) ? json_decode(file_get_contents($f), true) : false; } function set_transient($k, $v, $s) { global $O; file_put_contents("$O/t_$k", json_encode($v)); }
function wp_salt($w) { return 'salz-' . $w; } function home_url($p) { return 'http://' . $_SERVER['HTTP_HOST'] . $p; } function add_query_arg($k, $v, $u) { return $u . '?' . $k . '=' . rawurlencode($v); }
function esc_html($t) { return htmlspecialchars((string) $t, ENT_QUOTES); } function esc_attr($t) { return esc_html($t); } function esc_url($t) { return esc_html($t); } function esc_url_raw($t) { return $t; }
function is_ssl() { return false; } function nocache_headers() {} function status_header($s) { http_response_code($s); } function wp_safe_redirect($u, $s) { WC()->session->save_data(); header('Location: ' . $u, true, $s); }
function sanitize_email($t) { return $t; } function wp_strip_all_tags($t) { return trim(strip_tags($t)); } function wp_json_encode($x, $o = 0) { return json_encode($x, $o); } function wc_get_cart_url() { return '/warenkorb/'; } function wc_clear_notices() {}
function wp_get_attachment_image_url($i, $g) { return '/bild.svg'; }
class WP_Error {} function is_wp_error($x) { return $x instanceof WP_Error; }
function wp_remote_post($url, $a) {
    global $O; file_put_contents("$O/anfragen", $a['body'] . "\n", FILE_APPEND);
    $c = curl_init($url); $k = array(); foreach ($a['headers'] as $n => $v) { $k[] = "$n: $v"; } $h = array();
    curl_setopt_array($c, array(CURLOPT_POST => true, CURLOPT_POSTFIELDS => $a['body'], CURLOPT_HTTPHEADER => $k, CURLOPT_RETURNTRANSFER => true, CURLOPT_PROXY => '', CURLOPT_TIMEOUT => $a['timeout'],
        CURLOPT_HEADERFUNCTION => function ($c, $z) use (&$h) { $t = explode(':', $z, 2); if (isset($t[1])) { $h[strtolower(trim($t[0]))] = trim($t[1]); } return strlen($z); }));
    $b = curl_exec($c); if ($b === false) { return new WP_Error(); }
    global $L; if (!empty($L['verfaelscht'])) { $b = str_replace('abgeholt', 'erledigt', $b); }
    return array('code' => curl_getinfo($c, CURLINFO_RESPONSE_CODE), 'body' => $b, 'h' => $h);
}
function wp_remote_retrieve_response_code($a) { return $a['code']; } function wp_remote_retrieve_body($a) { return $a['body']; } function wp_remote_retrieve_header($a, $k) { return isset($a['h'][$k]) ? $a['h'][$k] : ''; }
class Produkt {
    public $id, $typ, $d; function __construct($id, $typ, $d) { $this->id = $id; $this->typ = $typ; $this->d = $d + array('kat' => '', 'eltern' => 0, 'attr' => array(), 'kaufbar' => true, 'lager' => true, 'status' => 'publish'); }
    function is_type($t) { return $t === $this->typ; } function is_purchasable() { return $this->d['kaufbar']; } function is_in_stock() { return $this->d['lager']; } function get_status() { return $this->d['status']; } function get_parent_id() { return $this->d['eltern']; }
    function get_variation_attributes() { return $this->d['attr']; } function get_image_id() { return 1; }
}
$W = array(500 => new Produkt(500, 'variable', array('kat' => 'eistorten')), 5001 => new Produkt(5001, 'variation', array('eltern' => 500, 'attr' => array('attribute_groesse' => '20 cm'))), 600 => new Produkt(600, 'simple', array('kat' => 'eispralinen')),
    610 => new Produkt(610, 'simple', array('kat' => 'eispralinen', 'kaufbar' => false)), 900 => new Produkt(900, 'simple', array('kat' => 'eisvitrinen')));
function wc_get_product($id) { global $W; return isset($W[$id]) ? $W[$id] : false; } function has_term($k, $x, $id) { global $W; return isset($W[$id]) && in_array($W[$id]->d['kat'], $k, true); }
class Position { public $p; function __construct($p) { $this->p = $p; } function get_product_id() { return $this->p[0]; } function get_variation_id() { return $this->p[1]; } function get_quantity() { return $this->p[2]; } function get_name() { return $this->p[3]; } function get_meta($k) { return ''; } }
class WC_Order {
    public $id, $d; function __construct($id) { global $L; $this->id = $id; $this->d = $L['bestellungen'][$id]; }
    function get_id() { return $this->id; } function get_order_key() { return 'wc_order_' . $this->id; } function get_order_number() { return (string) $this->id; } function get_status() { return $this->d['status']; } function get_total() { return $this->d['summe']; }
    function get_meta($k) { return isset($this->d['meta'][$k]) ? $this->d['meta'][$k] : ''; } function get_date_created() { return new DateTime('@' . (time() - 86400)); } function get_items() { $r = array(); foreach ($this->d['posten'] as $i => $p) { $r[$i + 11] = new Position($p); } return $r; }
    function update_meta_data($k, $v) { $this->d['meta'][$k] = $v; } function save() { global $L, $O; $L['bestellungen'][$this->id] = $this->d; file_put_contents("$O/lage.json", json_encode($L)); } function add_order_note($t) {}
}
function wc_get_order($id) { global $L; return isset($L['bestellungen'][$id]) ? new WC_Order($id) : false; }
class Sitzung { public $d, $f; function __construct() { global $O; $id = isset($_COOKIE['wc']) ? preg_replace('/\W/', '', $_COOKIE['wc']) : bin2hex(random_bytes(8)); if (!isset($_COOKIE['wc'])) { setcookie('wc', $id, 0, '/'); } $this->f = "$O/s_$id"; $this->d = is_file($this->f) ? json_decode(file_get_contents($this->f), true) : array(); }
    function get($k) { return isset($this->d[$k]) ? $this->d[$k] : null; } function set($k, $v) { $this->d[$k] = $v; } function set_customer_session_cookie($x) {} function save_data() { file_put_contents($this->f, json_encode($this->d)); } }
class Korb { function get_cart() { return WC()->session->get('korb') ?: array(); } function add_to_cart($p, $m, $v, $a) { $k = "$p-$v"; $c = $this->get_cart(); $c[$k] = array('quantity' => $m + (isset($c[$k]) ? $c[$k]['quantity'] : 0), 'attr' => $a); WC()->session->set('korb', $c); return $k; } }
function WC() { static $w; if (!$w) { $w = (object) array('session' => new Sitzung(), 'cart' => new Korb()); } return $w; }
require dirname(__DIR__) . '/wordpress/opa-peters-bestelllink/opa-peters-bestelllink.php';
haken('plugins_loaded');
if ($weg === '/link') { echo OPB_Bestelllink::link(new WC_Order((int) $_GET['id'])); exit; }
if ($weg === '/mail') { haken('woocommerce_email_after_order_table', new WC_Order(41), isset($_GET['betrieb']), isset($_GET['text']), (object) array('id' => $_GET['art'])); exit; }
if ($weg === '/aktion') { haken('woocommerce_order_action_' . $_GET['was'], new WC_Order(41)); exit; }
if ($weg === '/korb') { header('Content-Type: application/json'); echo json_encode(WC()->session->get('korb')); exit; }
haken('template_redirect'); echo 'NORMALE SEITE';
