<?php
/**
 * Kleine WordPress-Testdoubles für das Plugin „Bestellübertragung“ (nur Entwicklungsrechner, nur künstliche Daten).
 * Datenbank: SQLite-Datei statt MySQL (gleiche Abfragen; das Plugin nutzt nur einfaches SQL).
 */
define('ABSPATH', __DIR__ . '/');
define('ARRAY_A', 'ARRAY_A');

class WP_Error {
    public $errors = array(); public $data = null;
    public function __construct($code = '', $msg = '', $data = null) { if ($code) { $this->errors[$code] = $msg; } $this->data = $data; }
    public function get_error_message() { return reset($this->errors) ?: ''; }
    public function get_error_code() { return key($this->errors); }
    public function get_error_data() { return $this->data; }
}
class WP_REST_Response {
    public $headers = array(); public $status; private $data;
    public function __construct($data, $status = 200) { $this->data = $data; $this->status = $status; }
    public function get_data() { return $this->data; }
    public function header($k, $v) { $this->headers[$k] = $v; }
}
class WP_REST_Request {
    private $m, $route, $query, $headers, $body;
    public function __construct($m, $route, $query = array(), $headers = array(), $body = '') {
        $this->m = $m; $this->route = $route; $this->query = $query; $this->body = $body;
        $this->headers = array();
        foreach ($headers as $k => $v) { $this->headers[strtolower(str_replace('-', '_', $k))] = $v; }
    }
    public function get_method() { return $this->m; }
    public function get_route() { return $this->route; }
    public function get_query_params() { return $this->query; }
    public function get_param($k) { return isset($this->query[$k]) ? $this->query[$k] : null; }
    public function get_header($k) { $k = strtolower(str_replace('-', '_', $k)); return isset($this->headers[$k]) ? $this->headers[$k] : null; }
    public function get_body() { return $this->body; }
}

class TestWpdb {
    public $prefix = 'wp_'; public $pdo;
    public function __construct($datei) {
        $this->pdo = new PDO('sqlite:' . $datei);
        $this->pdo->setAttribute(PDO::ATTR_ERRMODE, PDO::ERRMODE_EXCEPTION);
        $this->pdo->exec('PRAGMA busy_timeout=5000');
    }
    public function get_charset_collate() { return ''; }
    public function prepare($sql, ...$args) {
        $i = 0; $pdo = $this->pdo;
        return preg_replace_callback('/%[sd]/', function ($m) use (&$i, $args, $pdo) {
            $v = $args[$i++];
            return $m[0] === '%d' ? (string) (int) $v : $pdo->quote((string) $v);
        }, $sql);
    }
    public function query($sql) { return $this->pdo->exec($sql); }
    public function get_results($sql, $art = null) { return $this->pdo->query($sql)->fetchAll(PDO::FETCH_ASSOC); }
    public function get_row($sql, $art = null) { $r = $this->pdo->query($sql)->fetch(PDO::FETCH_ASSOC); return $r ?: null; }
    public function get_var($sql) { $r = $this->pdo->query($sql)->fetch(PDO::FETCH_NUM); return $r ? $r[0] : null; }
    public function get_col($sql) { return $this->pdo->query($sql)->fetchAll(PDO::FETCH_COLUMN, 0); }
    public function insert($t, $werte) {
        $k = array_keys($werte);
        $st = $this->pdo->prepare("INSERT INTO $t (" . implode(',', $k) . ") VALUES (" . implode(',', array_fill(0, count($k), '?')) . ")");
        return $st->execute(array_values($werte));
    }
    public function update($t, $werte, $wo) {
        $s = array(); $p = array();
        foreach ($werte as $k => $v) { $s[] = "$k=?"; $p[] = $v; }
        $w = array(); foreach ($wo as $k => $v) { $w[] = "$k=?"; $p[] = $v; }
        return $this->pdo->prepare("UPDATE $t SET " . implode(',', $s) . " WHERE " . implode(' AND ', $w))->execute($p);
    }
}
function dbDelta($sql) {
    // MySQL-Tabellenbeschreibung → SQLite (nur für diesen Prüfstand)
    global $wpdb;
    $t = $wpdb->prefix . 'opbu_ausgang';
    $wpdb->pdo->exec("CREATE TABLE IF NOT EXISTS $t (id INTEGER PRIMARY KEY AUTOINCREMENT, quelle TEXT NOT NULL, fremd_id TEXT NOT NULL,
        bestellnummer TEXT NOT NULL DEFAULT '', bestellart TEXT NOT NULL DEFAULT '', bestelldatum TEXT NULL, ziel_url TEXT NULL, rumpf TEXT NULL,
        signatur TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'offen', versuche INTEGER NOT NULL DEFAULT 0, naechster_versuch TEXT NULL,
        letzter_code INTEGER NOT NULL DEFAULT 0, letzter_fehler TEXT NOT NULL DEFAULT '', erfasst TEXT NOT NULL, bestaetigt TEXT NULL,
        ergebnis TEXT NOT NULL DEFAULT '', UNIQUE (quelle, fremd_id))");
}

$GLOBALS['optionen'] = array(); $GLOBALS['hooks'] = array(); $GLOBALS['routen'] = array(); $GLOBALS['gesendet'] = array();
$GLOBALS['zentrale'] = 'ok';      // ok | aus | fehler500 | abgelehnt
$GLOBALS['geheim'] = getenv('OPBU_TEST_GEHEIM') ?: 'nur-kuenstlicher-testschluessel';
function op_uebergabe_geheimnis() { return $GLOBALS['geheim']; }
function get_option($k, $d = false) { return array_key_exists($k, $GLOBALS['optionen']) ? $GLOBALS['optionen'][$k] : $d; }
function update_option($k, $v, $a = null) { $GLOBALS['optionen'][$k] = $v; return true; }
// Transients dauerhaft in der Testdatenbank, damit der Schutz gegen Wiederholung auch über mehrere Anfragen (Webserver) wirkt
function _tr() { global $wpdb; $wpdb->pdo->exec('CREATE TABLE IF NOT EXISTS tr (k TEXT PRIMARY KEY, v TEXT, bis INTEGER)'); return $wpdb->pdo; }
function get_transient($k) { $st = _tr()->prepare('SELECT v FROM tr WHERE k=? AND bis>?'); $st->execute(array($k, time())); $r = $st->fetchColumn(); return $r === false ? false : $r; }
function set_transient($k, $v, $ttl) { _tr()->prepare('INSERT OR REPLACE INTO tr VALUES (?,?,?)')->execute(array($k, $v, time() + $ttl)); return true; }
function delete_transient($k) { _tr()->prepare('DELETE FROM tr WHERE k=?')->execute(array($k)); return true; }
function add_action($n, $c, $p = 10, $a = 1) { $GLOBALS['hooks'][$n][] = $c; }
function add_filter($n, $c, $p = 10, $a = 1) { add_action($n, $c, $p, $a); }
function apply_filters($n, $v) { return $v; }
function register_activation_hook($f, $c) {}
function register_deactivation_hook($f, $c) {}
function wp_next_scheduled($h) { return true; }
function wp_schedule_event($t, $r, $h) { return true; }
function wp_clear_scheduled_hook($h) { return true; }
function register_rest_route($ns, $r, $a) { $GLOBALS['routen']['/' . $ns . $r] = $a; }
function sanitize_text_field($x) { return trim(strip_tags((string) $x)); }
function wp_strip_all_tags($t) { return trim(strip_tags((string) $t)); }
function sanitize_key($x) { return preg_replace('/[^a-z0-9_\-]/', '', strtolower((string) $x)); }
function wp_json_encode($x, $o = 0) { return json_encode($x, $o); }
function wp_timezone() { return new DateTimeZone('Europe/Berlin'); }
function is_wp_error($x) { return $x instanceof WP_Error; }
function wp_list_pluck($l, $k) { return array_map(function ($e) use ($k) { return $e[$k]; }, $l); }
function post_type_exists($t) { return false; }
function wp_remote_retrieve_response_code($r) { return $r['response']['code']; }
function wp_remote_retrieve_body($r) { return $r['body']; }
function zentrale_antwort() {
    switch ($GLOBALS['zentrale']) {
        case 'aus': return new WP_Error('http_request_failed', 'cURL error 7');
        case 'fehler500': return array('response' => array('code' => 500), 'body' => '');
        case 'abgelehnt': return array('response' => array('code' => 400), 'body' => '{"ok":false}');
        default: return array('response' => array('code' => 200), 'body' => '{"ok":true}');
    }
}
/** Nachgebautes wp_remote_post: ruft pre_http_request und http_api_debug wie WordPress auf. */
function wp_remote_post($url, $args) {
    foreach (isset($GLOBALS['hooks']['http_request_args']) ? $GLOBALS['hooks']['http_request_args'] : array() as $c) { $args = call_user_func($c, $args, $url); }
    foreach (isset($GLOBALS['hooks']['pre_http_request']) ? $GLOBALS['hooks']['pre_http_request'] : array() as $c) {
        $r = call_user_func($c, false, $args, $url); if ($r !== false) { return $r; }
    }
    $GLOBALS['gesendet'][] = array($url, $args);
    $antwort = zentrale_antwort();
    foreach (isset($GLOBALS['hooks']['http_api_debug']) ? $GLOBALS['hooks']['http_api_debug'] : array() as $c) {
        call_user_func($c, $antwort, 'response', 'WpOrg\Requests\Requests', $args, $url);
    }
    return $antwort;
}

$GLOBALS['wpdb'] = new TestWpdb(getenv('OPBU_TEST_DB') ?: ':memory:');
require __DIR__ . '/../wordpress/opa-peters-bestelluebertragung/opa-peters-bestelluebertragung.php';
