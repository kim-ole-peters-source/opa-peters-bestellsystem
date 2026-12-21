<?php
/** Nur Prüfstand: beantwortet /wp-json/opa-peters/v1/abgleich/* wie WordPress (php -S 127.0.0.1:PORT diese_datei). */
require __DIR__ . '/wordpress_bestelluebertragung_stubs.php';
OPBU_Uebertragung::start();
OPBU_Uebertragung::routen();
$pfad = parse_url($_SERVER['REQUEST_URI'], PHP_URL_PATH);
if (strpos($pfad, '/testhilfe/senden') === 0) {          // Testhilfe: eine Sendung über die Webseite verschicken (Zentrale aus/an)
    $GLOBALS['zentrale'] = $_GET['zentrale'] ?? 'aus';
    $rumpf = file_get_contents('php://input');
    wp_remote_post('https://bestellung.example.invalid/api/webshop-bestellung', array('body' => $rumpf,
        'headers' => array('X-OP-Signatur' => hash_hmac('sha256', $rumpf, $GLOBALS['geheim']))));
    echo 'ok'; return true;
}
$route = substr($pfad, strlen('/wp-json'));
if (!isset($GLOBALS['routen'][$route])) { http_response_code(404); echo '{"code":"rest_no_route"}'; return true; }
$def = $GLOBALS['routen'][$route];
if ($_SERVER['REQUEST_METHOD'] !== $def['methods']) { http_response_code(404); return true; }
$anfrage = new WP_REST_Request($_SERVER['REQUEST_METHOD'], $route, $_GET, getallheaders(), file_get_contents('php://input'));
$ok = call_user_func($def['permission_callback'], $anfrage);
$ergebnis = $ok === true ? call_user_func($def['callback'], $anfrage) : $ok;
header('Content-Type: application/json');
if (is_wp_error($ergebnis)) { $d = $ergebnis->get_error_data(); http_response_code($d['status'] ?? 500); echo json_encode(array('code' => $ergebnis->get_error_code())); return true; }
foreach ($ergebnis->headers as $k => $v) { header("$k: $v"); }
if (!OPBU_Uebertragung::roh_ausliefern(false, $ergebnis, $anfrage, null)) { echo json_encode($ergebnis->get_data()); }
return true;
