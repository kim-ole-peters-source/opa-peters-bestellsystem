<?php
/**
 * Prüfstand für das WordPress-Plugin „Bestellübertragung“ – ohne WordPress, ohne Netz, nur künstliche Daten.
 *   php werkzeuge/wordpress_bestelluebertragung_test.php
 * Der Gegentest mit der echten Zentrale-Seite (Python) läuft über  werkzeuge/wordpress_bestelluebertragung_gegentest.py
 */
require __DIR__ . '/wordpress_bestelluebertragung_stubs.php';
OPBU_Uebertragung::start();
global $wpdb;
$T = OPBU_Uebertragung::tabelle();
$anz = 0;
function test($name, $ok) { global $anz; if (!$ok) { fwrite(STDERR, "FEHLER: $name\n"); exit(1); } echo 'OK ' . (++$anz) . ' ' . $name . "\n"; }
function zeile($fremd) { global $wpdb, $T; return $wpdb->get_row($wpdb->prepare("SELECT * FROM $T WHERE fremd_id=%s", $fremd)); }
function bestellung($nr, $quelle = 'webshop', $produkt = 'Eistorte Vanille') {
    return json_encode(array('quelle' => $quelle, 'fremd_id' => (string) $nr, 'bestellnummer' => (string) $nr, 'bestellt_am' => '2026-12-20 14:30:00',
        'kunde_name' => 'Test Kundin', 'kunde_email' => 'test@example.invalid', 'summe' => 39.5, 'posten' => array(array('produkt' => $produkt, 'menge' => 1))));
}
function senden($rumpf) {
    return wp_remote_post('https://bestellung.example.invalid/api/webshop-bestellung',
        array('body' => $rumpf, 'headers' => array('Content-Type' => 'application/json', 'X-OP-Signatur' => hash_hmac('sha256', $rumpf, $GLOBALS['geheim']))));
}
function faellig_machen() { global $wpdb, $T; $wpdb->query("UPDATE $T SET naechster_versuch='2000-01-01 00:00:00'"); delete_transient('opbu_laeuft'); }

// ---- 1. Mitschreiben und Bestätigen
$GLOBALS['zentrale'] = 'ok';
senden(bestellung(1001));
$z = zeile('1001');
test('Sendung wird vor dem Senden mitgeschrieben', $z !== null);
test('Antwort ok der Zentrale bestätigt die Sendung', $z['status'] === 'bestaetigt' && $z['ergebnis'] === 'direkt');
test('Bestellart erkannt (Eistorte)', $z['bestellart'] === 'eistorte');
test('Bestelldatum als UTC gespeichert (14:30 Berlin = 13:30 UTC)', $z['bestelldatum'] === '2026-12-20 13:30:00');

// ---- 2. Zentrale aus: bleibt offen, wachsende Abstände, ohne Ende
$GLOBALS['zentrale'] = 'aus';
senden(bestellung(1002, 'webshop', 'Eispralinen 12 Stück'));
$z = zeile('1002');
test('Zentrale nicht erreichbar: Sendung bleibt offen', $z['status'] === 'offen' && (int) $z['versuche'] === 1 && (int) $z['letzter_code'] === 0);
test('Fehlertext ohne Kundendaten', strpos($z['letzter_fehler'], 'nicht erreichbar') !== false && strpos($z['letzter_fehler'], 'Test') === false);
$warte = strtotime($z['naechster_versuch'] . ' UTC') - time();
test('nächster Versuch nach etwa 40 Minuten', $warte > 39 * 60 && $warte <= 40 * 60 + 5);
$vorher = count($GLOBALS['gesendet']);
for ($i = 0; $i < 30; $i++) { faellig_machen(); OPBU_Uebertragung::wiederholen(); }
$z = zeile('1002');
test('30 Fehlversuche: immer noch offen (keine Zeitgrenze)', $z['status'] === 'offen' && (int) $z['versuche'] === 31);
$warte = strtotime($z['naechster_versuch'] . ' UTC') - time();
test('danach stündlich', $warte > 59 * 60 && $warte <= 60 * 60 + 5);
test('Wiederholungen werden nicht erneut mitgeschrieben (kein Doppel)', (int) $wpdb->get_var("SELECT COUNT(*) FROM $T WHERE fremd_id='1002'") === 1);
test('jede Wiederholung trägt die Kennzeichnung Wiederholung', count(array_filter(array_slice($GLOBALS['gesendet'], $vorher), function ($g) { return !empty($g[1]['headers']['X-OPBU-Wiederholung']); })) === 30);

// ---- 3. Mehrere offen, Zentrale aus: kein Dauerfeuer (bricht nach dem ersten Fehler ab)
for ($n = 2000; $n < 2015; $n++) { senden(bestellung($n)); }
faellig_machen();
$vorher = count($GLOBALS['gesendet']);
OPBU_Uebertragung::wiederholen();
test('Zentrale aus: je Durchgang nur ein Versuch', count($GLOBALS['gesendet']) - $vorher === 1);

// ---- 4. Zentrale wieder da: alle offenen werden zugestellt, höchstens 10 je Durchgang
$GLOBALS['zentrale'] = 'ok';
faellig_machen(); $vorher = count($GLOBALS['gesendet']);
$n1 = OPBU_Uebertragung::wiederholen();
test('höchstens 10 je Durchgang', $n1 === 10 && count($GLOBALS['gesendet']) - $vorher === 10);
faellig_machen(); OPBU_Uebertragung::wiederholen();
test('nach zwei Durchgängen alles bestätigt', (int) $wpdb->get_var("SELECT COUNT(*) FROM $T WHERE status<>'bestaetigt'") === 0);
test('Wiederholung frisch unterschrieben', hash_equals(hash_hmac('sha256', end($GLOBALS['gesendet'])[1]['body'], $GLOBALS['geheim']), end($GLOBALS['gesendet'])[1]['headers']['X-OP-Signatur']));

// ---- 5. Server-Fehler 500 und abgelehnt 400
$GLOBALS['zentrale'] = 'fehler500';
senden(bestellung(3001));
test('Fehler 500: offen, wird wiederholt', zeile('3001')['status'] === 'offen' && (int) zeile('3001')['letzter_code'] === 500);
$GLOBALS['zentrale'] = 'abgelehnt';
senden(bestellung(3002));
$z = zeile('3002'); $warte = strtotime($z['naechster_versuch'] . ' UTC') - time();
test('Abgelehnt (400): bleibt sichtbar, neuer Versuch alle 6 Stunden', $z['status'] === 'abgelehnt' && $warte > 359 * 60);

// ---- 6. Nicht-blockierende Sendung (Antwort unbekannt) bleibt offen, Reservierung erkannt
$GLOBALS['zentrale'] = 'ok';
$r = bestellung(77, 'reservierung');
foreach ($GLOBALS['hooks']['pre_http_request'] as $c) { call_user_func($c, false, array('body' => $r, 'headers' => array()), 'https://x.invalid/api/webshop-bestellung'); }
foreach ($GLOBALS['hooks']['http_api_debug'] as $c) { call_user_func($c, zentrale_antwort(), 'response', 'x', array('body' => $r, 'blocking' => false), 'https://x.invalid/api/webshop-bestellung'); }
test('Antwort unbekannt: bleibt offen bis zur Bestätigung', zeile('77')['status'] === 'offen' && zeile('77')['bestellart'] === 'eisvitrine');
senden(json_encode(array('x' => 1)));
test('Sendung ohne Kennung wird nicht mitgeschrieben', (int) $wpdb->get_var("SELECT COUNT(*) FROM $T WHERE fremd_id=''") === 0);
wp_remote_post('https://andere-seite.invalid/api/irgendwas', array('body' => bestellung(9999)));
test('andere Adressen werden nicht mitgeschrieben', zeile('9999') === null);

// ---- 7. Unterschrift der Abgleichsanfragen
function anfrage($methode, $route, $param, $body = '', $zeit = null, $nonce = null, $schluessel = null) {
    $zeit = $zeit === null ? (string) time() : (string) $zeit;
    $nonce = $nonce ?: bin2hex(random_bytes(16));
    $sig = hash_hmac('sha256', OPBU_Uebertragung::kanonisch($methode, $route, $param, $zeit, $nonce, $body), $schluessel ?: $GLOBALS['geheim']);
    return new WP_REST_Request($methode, '/opa-peters/v1/abgleich/' . $route, $param, array('X-OP-Zeit' => $zeit, 'X-OP-Nonce' => $nonce, 'X-OP-Signatur' => $sig), $body);
}
test('gültige Anfrage wird angenommen', OPBU_Uebertragung::pruefen(anfrage('GET', 'status', array('n' => 'a1'))) === true);
test('falscher Schlüssel wird abgewiesen', is_wp_error(OPBU_Uebertragung::pruefen(anfrage('GET', 'status', array(), '', null, null, 'falsch'))));
test('alte Anfrage (10 Minuten) wird abgewiesen', is_wp_error(OPBU_Uebertragung::pruefen(anfrage('GET', 'status', array(), '', time() - 600))));
$a = anfrage('GET', 'status', array('n' => 'x'));
OPBU_Uebertragung::pruefen($a);
test('dieselbe Anfrage ein zweites Mal wird abgewiesen', is_wp_error(OPBU_Uebertragung::pruefen($a)));
$a = anfrage('GET', 'bestellungen', array('modus' => 'offen'));
$b = new WP_REST_Request('GET', $a->get_route(), array('modus' => 'zeitraum'), array('X-OP-Zeit' => $a->get_header('x_op_zeit'), 'X-OP-Nonce' => $a->get_header('x_op_nonce'), 'X-OP-Signatur' => $a->get_header('x_op_signatur')));
test('veränderte Parameter werden abgewiesen', is_wp_error(OPBU_Uebertragung::pruefen($b)));
test('unzulässige Zeichen werden abgewiesen', is_wp_error(OPBU_Uebertragung::pruefen(anfrage('GET', 'eintrag', array('fremd_id' => "1' OR 1=1")))));
$alt = $GLOBALS['geheim']; $GLOBALS['geheim'] = '';
test('ohne Schlüssel: keine Daten (503)', is_wp_error(OPBU_Uebertragung::pruefen(anfrage('GET', 'status', array(), '', null, null, 'egal'))));
$GLOBALS['geheim'] = $alt;

// ---- 8. Fortlaufende Liste offener Sendungen und Bestätigen durch die Zentrale
$wpdb->query("UPDATE $T SET status='bestaetigt'");
$GLOBALS['zentrale'] = 'aus';
for ($n = 5000; $n < 5023; $n++) { senden(bestellung($n)); }
$geholt = array(); $nach = 0;
for ($s = 0; $s < 10; $s++) {
    $r = OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('modus' => 'offen', 'nach' => (string) $nach, 'pro_seite' => '10')))->get_data();
    if (!$r['eintraege']) { break; }
    foreach ($r['eintraege'] as $e) { $geholt[] = $e['fremd_id']; $nach = $e['zeile']; }
    // die Zentrale bestätigt nach jeder Seite – darf nichts überspringen
    $best = json_encode(array('eintraege' => array_map(function ($e) { return array('quelle' => $e['quelle'], 'fremd_id' => $e['fremd_id'], 'ergebnis' => 'neu'); }, $r['eintraege'])));
    OPBU_Uebertragung::r_bestaetigen(anfrage('POST', 'bestaetigen', array(), $best));
}
test('offene Liste: alle 23 genau einmal geliefert, trotz Bestätigen zwischendurch', count($geholt) === 23 && count(array_unique($geholt)) === 23);
test('nach Bestätigung keine offenen Sendungen mehr', (int) $wpdb->get_var("SELECT COUNT(*) FROM $T WHERE status IN ('offen','abgelehnt')") === 0);
test('Bestätigung einer unbekannten Bestellung legt einen Merkeintrag an (kein Neuversand)', (function () use ($wpdb, $T) {
    OPBU_Uebertragung::r_bestaetigen(anfrage('POST', 'bestaetigen', array(), json_encode(array('eintraege' => array(array('quelle' => 'eistonne', 'fremd_id' => '4711'))))));
    $z = zeile('4711'); return $z && $z['status'] === 'bestaetigt' && $z['rumpf'] === '';
})());

// ---- 9. Zeitraum
$r = OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => '2026-12-20', 'bis' => '2026-12-20')))->get_data();
test('Zeitraum 20.12.: findet die mitgeschriebenen Bestellungen des Tages', $r['gesamt'] >= 23);
$r = OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => '2026-12-21', 'bis' => '2026-12-21')))->get_data();
test('Zeitraum 21.12.: keine', $r['gesamt'] === 0);
test('ungültiger Zeitraum wird abgewiesen', is_wp_error(OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => '2026-12-21', 'bis' => '2025-01-01')))));
test('Zeitraum über 400 Tage wird abgewiesen', is_wp_error(OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => '2024-01-01', 'bis' => '2026-01-01')))));

// ---- 10. Antwort unterschrieben, Aufräumen
$a = anfrage('GET', 'status', array());
$antwort = OPBU_Uebertragung::r_status($a);
ob_start(); OPBU_Uebertragung::roh_ausliefern(false, $antwort, $a, null); $roh = ob_get_clean();
test('Antwort trägt gültige Unterschrift über die ausgelieferten Bytes',
     hash_equals(hash_hmac('sha256', "op-abgleich-antwort-v1\n" . $a->get_header('x_op_nonce') . "\n" . $roh, $GLOBALS['geheim']), $antwort->headers['X-OP-Signatur']));
test('Statusantwort enthält keine Kundendaten', strpos($roh, 'example.invalid') === false && strpos($roh, 'Test Kundin') === false);
$wpdb->query("UPDATE $T SET bestaetigt='2020-01-01 00:00:00' WHERE fremd_id='1001'");
OPBU_Uebertragung::aufraeumen();
test('bestätigte Sendungen nach 90 Tagen verschlankt, offene nie', zeile('1001')['rumpf'] === '' && zeile('3001')['rumpf'] !== '');

// ---- 11. Geänderte Bestellung: nur die angekommene Fassung gilt als bestätigt
$GLOBALS['zentrale'] = 'aus';
senden(bestellung(6001, 'webshop', 'Eistorte Alt'));
$alt = OPBU_Uebertragung::r_eintrag(anfrage('GET', 'eintrag', array('quelle' => 'webshop', 'fremd_id' => '6001')))->get_data();
senden(bestellung(6001, 'webshop', 'Eistorte Neu'));          // Änderung, während die Zentrale die alte Fassung gerade verarbeitet
$best = function ($stand) { OPBU_Uebertragung::r_bestaetigen(anfrage('POST', 'bestaetigen', array(), json_encode(array('eintraege' => array(array('quelle' => 'webshop', 'fremd_id' => '6001', 'ergebnis' => 'neu', 'stand' => $stand)))))); };
$best($alt['stand']);
test('Bestätigung der alten Fassung lässt die neuere offen', zeile('6001')['status'] === 'offen' && strpos(zeile('6001')['rumpf'], 'Eistorte Neu') !== false);
$neu = OPBU_Uebertragung::r_eintrag(anfrage('GET', 'eintrag', array('quelle' => 'webshop', 'fremd_id' => '6001')))->get_data();
$best($neu['stand']);
test('Bestätigung der neuen Fassung schließt sie ab', zeile('6001')['status'] === 'bestaetigt');
senden(bestellung(6002, 'webshop', 'Eistorte Neu'));
$frueher = bestellung(6002, 'webshop', 'Eistorte Alt');
foreach ($GLOBALS['hooks']['http_api_debug'] as $c) { call_user_func($c, array('response' => array('code' => 200), 'body' => '{"ok":true}'), 'response', 'x', array('body' => $frueher), 'https://x.invalid/api/webshop-bestellung'); }
test('verspätete Antwort auf eine ältere Fassung bestätigt die neuere nicht', zeile('6002')['status'] === 'offen');

// ---- 12. Nachbauen nie gesendeter Bestellungen erst nach der Wartezeit
if (!function_exists('wc_get_orders')) { function wc_get_orders($a) { $GLOBALS['wc_abfragen'][] = $a; return array(); } }
$GLOBALS['wc_abfragen'] = array();
$heute = (new DateTimeImmutable('now', wp_timezone()))->format('Y-m-d');
$gestern = (new DateTimeImmutable('-1 day', wp_timezone()))->format('Y-m-d');
OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => $gestern, 'bis' => $heute)));
$ende = (int) explode('...', $GLOBALS['wc_abfragen'][0]['date_created'])[1];
test('frische Bestellungen (unter 15 Minuten) werden nicht nachgebaut', $ende <= time() - 899 && $ende >= time() - 905);
OPBU_Uebertragung::r_bestellungen(anfrage('GET', 'bestellungen', array('von' => '2026-12-20', 'bis' => '2026-12-20')));
test('ältere Zeiträume unverändert bis Tagesende', (int) explode('...', $GLOBALS['wc_abfragen'][1]['date_created'])[1] === strtotime('2026-12-21 00:00:00 Europe/Berlin') - 1);

// ---- 13. Zusammenspiel mit der vorhandenen Übergabe (Snippets 144/152, Feldnamen am 28.12.2026 auf der Webseite gelesen)
$GLOBALS['vorgemerkt'] = array();
$GLOBALS['beitraege'] = array(
    7001 => (object) array('ID' => 7001, 'post_type' => 'opr2_reservation', 'post_status' => 'publish', 'post_title' => 'OPV-007001', 'post_content' => ''),
    7002 => (object) array('ID' => 7002, 'post_type' => 'opkw_eistonne', 'post_status' => 'private', 'post_title' => '2027-01-03 · Test Kunde', 'post_content' => ''),
);
$GLOBALS['beitragsfelder'] = array(7001 => array('_opr2_status' => 'confirmed', '_opr2_customer_name' => 'Test Kundin', '_opr2_date' => '2027-01-05', '_opr2_quantity' => '2'), 7002 => array());
function get_post($id) { return isset($GLOBALS['beitraege'][$id]) ? $GLOBALS['beitraege'][$id] : null; }
function get_post_meta($id, $k = '', $einzeln = false) {
    $f = $GLOBALS['beitragsfelder'][$id];
    if ($k === '') { return array_map(function ($v) { return array($v); }, $f); }
    return isset($f[$k]) ? $f[$k] : '';
}
function feld_setzen($id, $k, $v) {
    $GLOBALS['beitragsfelder'][$id][$k] = $v;
    foreach (isset($GLOBALS['hooks']['updated_post_meta']) ? $GLOBALS['hooks']['updated_post_meta'] : array() as $c) { call_user_func($c, 1, $id, $k); }
}
feld_setzen(7001, '_opr2_status', 'confirmed');
test('ohne das vorhandene Snippet: kein Fehler beim Statuswechsel', true);
// verkürzte Nachbildung der Funktionen aus Snippet 152
if (!function_exists('op_res_vormerken')) {      // erst ab hier vorhanden
function op_res_vormerken($id, $post = null) { if (get_post($id)->post_type === 'opr2_reservation') { $GLOBALS['vorgemerkt'][$id] = 1; } }
function op_res_daten($id) {
    return array('quelle' => 'reservierung', 'fremd_id' => (string) $id, 'bestellnummer' => 'OPV-007001', 'bestellt_am' => '2026-12-20 10:00:00',
        'kunde_name' => get_post_meta($id, '_opr2_customer_name', true), 'abholdatum' => get_post_meta($id, '_opr2_date', true), 'bestellstatus' => get_post_meta($id, '_opr2_status', true),
        'posten' => array(array('produkt' => 'Mobile Eisvitrine', 'menge' => (float) get_post_meta($id, '_opr2_quantity', true))));
}
}
feld_setzen(7001, '_opr2_notes', 'x');
test('andere Felder lösen keine Übergabe aus', !$GLOBALS['vorgemerkt']);
$d = OPBU_Uebertragung::beitrag_nachbauen('opr2_reservation', 7001);
test('Nachbauen nutzt die Daten der normalen Übergabe (Name, Abholtag, Gerät, Menge)', $d['kunde_name'] === 'Test Kundin' && $d['abholdatum'] === '2027-01-05' && $d['posten'][0]['menge'] === 2.0 && $d['abgleich_nachgebaut'] === true);
feld_setzen(7001, '_opr2_status', 'cancelled');
test('„Stornieren“ merkt die Übergabe vor (bisher ging sie nie raus)', isset($GLOBALS['vorgemerkt'][7001]));
test('nie gesendete, schon stornierte Reservierung wird nicht nachgebaut', OPBU_Uebertragung::beitrag_nachbauen('opr2_reservation', 7001) === null);

if (!defined('OP_UEBERGABE_ZIEL')) { define('OP_UEBERGABE_ZIEL', 'https://bestellung.example.invalid/api/webshop-bestellung'); }
function anfrage_ende() { foreach ($GLOBALS['hooks']['shutdown'] as $c) { call_user_func($c); } }
$GLOBALS['beitraege'][7001]->post_status = 'publish';
$vorherige = count($GLOBALS['gesendet']);
anfrage_ende();
$z = zeile('7001');
test('Statuswechsel steht am Ende der Anfrage als offene Sendung fest, ohne etwas zu senden', $z && $z['status'] === 'offen' && strpos($z['rumpf'], 'cancelled') !== false && count($GLOBALS['gesendet']) === $vorherige);
$GLOBALS['zentrale'] = 'ok';
faellig_machen(); OPBU_Uebertragung::wiederholen();
test('Vormerkung der normalen Übergabe verloren: das Plugin schickt die Stornierung selbst', zeile('7001')['status'] === 'bestaetigt' && zeile('7001')['ergebnis'] === 'wiederholung');
feld_setzen(7001, '_opr2_status', 'cancelled'); anfrage_ende();
test('derselbe Stand noch einmal: bleibt bestätigt', zeile('7001')['status'] === 'bestaetigt');
feld_setzen(7001, '_opr2_status', 'confirmed'); anfrage_ende();
senden(json_encode(op_res_daten(7001), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES));
test('kommt die normale Übergabe, bestätigt sie die festgehaltene Sendung', zeile('7001')['status'] === 'bestaetigt' && zeile('7001')['ergebnis'] === 'direkt');

$GLOBALS['zentrale'] = 'ok';
senden(bestellung(8001));
$bestaetigt = zeile('8001')['bestaetigt'];
$GLOBALS['zentrale'] = 'aus';
senden(bestellung(8001));
test('stündliche Wiederholung ohne Änderung öffnet Bestätigtes nicht wieder, auch wenn die Zentrale aus ist', zeile('8001')['status'] === 'bestaetigt' && zeile('8001')['bestaetigt'] === $bestaetigt);
senden(bestellung(8001, 'webshop', 'Eistorte Geändert'));
test('geänderter Inhalt wird weiterhin offen gehalten', zeile('8001')['status'] === 'offen');

// ---- Produktnummern je Position (ab 1.1.0)
class TestPosition {
    public $w; function __construct($pid, $vid, $menge, $meta = array()) { $this->w = array($pid, $vid, $menge, $meta); }
    public $netto = 0.0, $steuer = 0.0; function get_total() { return (string) $this->netto; } function get_total_tax() { return (string) $this->steuer; }
    function get_name() { return $this->w[0] === 500 ? 'Torte &amp; Eis - 15 cm' : 'Box'; } function get_product_id() { return $this->w[0]; } function get_variation_id() { return $this->w[1]; } function get_quantity() { return $this->w[2]; } function get_meta($k) { return isset($this->w[3][$k]) ? $this->w[3][$k] : ''; }
}
class TestBestellung { public $p, $nr; function __construct($nr, $p) { $this->nr = $nr; $this->p = $p; } function get_items() { if ($this->p === null) { throw new Exception('kaputt'); } return $this->p; } function get_order_number() { return $this->nr; } }
if (!function_exists('wc_get_order')) { function wc_get_order($id) { return isset($GLOBALS['bestellungen'][$id]) ? $GLOBALS['bestellungen'][$id] : false; } }
$GLOBALS['bestellungen'] = array(
    9001 => new TestBestellung('9001', array(11 => new TestPosition(500, 5001, 2), 12 => new TestPosition(600, 0, 1, array('_op_produkt_id' => '3', '_op_stueck_je' => '24', '_opw_tag' => '2027-01-09')))),
    9002 => new TestBestellung('9002', array(new TestPosition(500, 0, 1))), 9003 => new TestBestellung('9003', array(new TestPosition(500, 0, 5), new TestPosition(600, 0, 1))),
    9004 => new TestBestellung('4711', array(new TestPosition(500, 0, 2), new TestPosition(600, 0, 1))), 9005 => new TestBestellung('9005', null), 9006 => new TestBestellung('9006', array(new TestPosition(600, 0, 2), new TestPosition(500, 0, 1))));
function zwei($nr, $quelle = 'webshop') { return json_encode(array('quelle' => $quelle, 'fremd_id' => (string) $nr, 'bestellnummer' => (string) $nr, 'leer' => new stdClass(), 'notiz' => 'Größe „L“ / 1', 'summe' => 39.5,
    'posten' => array(array('produkt' => 'Torte & Eis', 'menge' => 2.0), array('produkt' => 'Box', 'menge' => 1))), JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES); }
function letzte() { return end($GLOBALS['gesendet'])[1]; }
$GLOBALS['zentrale'] = 'ok';
senden(zwei(9001));
$d = json_decode(letzte()['body'], true);
test('Produktnummer, Variante, Stückzahl und Abholtag je Position ergänzt', $d['posten'] === array(array('produkt' => 'Torte & Eis', 'menge' => 2, 'wp_produkt_id' => 500, 'wp_variante_id' => 5001), array('produkt' => 'Box', 'menge' => 1, 'wp_produkt_id' => 600, 'shop_produkt_id' => 3, 'stueck_je' => 24, 'abholdatum' => '2027-01-09')));
test('ergänzte Sendung gültig unterschrieben', letzte()['headers']['X-OP-Signatur'] === hash_hmac('sha256', letzte()['body'], $GLOBALS['geheim']));
test('mitgeschrieben und bestätigt ist genau die ergänzte Fassung', zeile('9001')['rumpf'] === letzte()['body'] && zeile('9001')['status'] === 'bestaetigt');
$ohne = json_decode(letzte()['body']); foreach ($ohne->posten as $p) { foreach (array('wp_produkt_id', 'wp_variante_id', 'shop_produkt_id', 'stueck_je', 'abholdatum') as $f) { unset($p->$f); } }
test('alles andere bleibt gleich, auch leere Felder und Sonderzeichen', $ohne == json_decode(zwei(9001)));
foreach (array(9002 => 'andere Anzahl Positionen', 9003 => 'andere Menge', 9006 => 'andere Reihenfolge', 9004 => 'andere Bestellnummer', 9005 => 'Fehler beim Lesen der Bestellung', 9099 => 'Bestellung unbekannt') as $nr => $text) {
    senden(zwei($nr)); test("$text: Sendung geht unverändert raus", letzte()['body'] === zwei($nr) && zeile((string) $nr)['status'] === 'bestaetigt');
}
senden(str_replace('"produkt":"Box"', '"produkt":"Box","variante":"24 Stück, 09.01.2027"', zwei(9001)));
test('Abholtag steht nicht zusätzlich in der Größe', json_decode(letzte()['body'], true)['posten'][1]['variante'] === '24 Stück');
senden(zwei(9001, 'reservierung')); test('Reservierungen bleiben unverändert', letzte()['body'] === zwei(9001, 'reservierung'));
wp_remote_post('https://bestellung.example.invalid/api/webshop-bestellung', array('body' => zwei(9001), 'headers' => array('X-OP-Signatur' => 'falsch')));
test('ungültig unterschriebene Sendung wird nicht nachträglich gültig gemacht', letzte()['body'] === zwei(9001) && letzte()['headers']['X-OP-Signatur'] === 'falsch');

// ---- Artikelpreise brutto (ab 1.1.3)
$pos = array(new TestPosition(500, 5001, 2), new TestPosition(600, 0, 1));
$pos[0]->netto = 71.96; $pos[0]->steuer = 5.04; $pos[1]->netto = 42.06; $pos[1]->steuer = 2.94;
$GLOBALS['bestellungen'][9010] = new TestBestellung('9010', $pos);
$mit = json_decode(zwei(9010), true); $mit['summe'] = 122.0;
$mit['posten'][0] += array('einzelpreis' => 35.98, 'gesamtpreis' => 71.96); $mit['posten'][1] += array('einzelpreis' => 42.06, 'gesamtpreis' => 42.06);
$preise = function () { $d = json_decode(letzte()['body'], true); return array_map(function ($p) { return array($p['einzelpreis'], $p['gesamtpreis']); }, $d['posten']); };
senden(json_encode($mit)); $erste = $preise();
test('Artikelpreise gehen brutto in die Zentrale', $erste == array(array(38.5, 77), array(45, 45)));
test('Artikelpreise ergeben zusammen die Bestellsumme', abs(array_sum(array_column($erste, 1)) - 122.0) < 0.001);
test('Sendung mit Bruttopreisen gültig unterschrieben', letzte()['headers']['X-OP-Signatur'] === hash_hmac('sha256', letzte()['body'], $GLOBALS['geheim']));
senden(letzte()['body']); test('erneutes Senden schlägt die Steuer nicht noch einmal auf', $preise() == $erste);
$pos[0]->steuer = $pos[1]->steuer = 0.0; senden(json_encode($mit));
test('ohne Mehrwertsteuer bleiben die Preise unverändert', $preise() == array(array(35.98, 71.96), array(42.06, 42.06)));

echo "$anz Prüfungen bestanden.\n";
