<?php
/** Shop-Abgleich-Plugin mit nachgebautem WooCommerce gegen eine echte Wegwerf-Instanz der Zentrale. Aufruf durch wordpress_shopabgleich_test.py */
define('ABSPATH', __DIR__ . '/');
define('OPA_PETERS_WEBSHOP_SECRET', getenv('GEHEIM'));
define('OPA_PETERS_ZENTRALE', getenv('BASIS'));
$OPT = array(); $META = array(); $NETZ = 'an'; $SPEICHERN = 0; $GESENDET = null;
function add_filter(...$a) {} function add_action(...$a) {} function register_activation_hook(...$a) {} function register_deactivation_hook(...$a) {}
function get_option($k, $d = false) { global $OPT; return array_key_exists($k, $OPT) ? $OPT[$k] : $d; }
function update_option($k, $v, $a = null) { global $OPT; $OPT[$k] = $v; return true; }
function get_transient($k) { return get_option('t_' . $k); } function set_transient($k, $v, $s) { update_option('t_' . $k, $v); } function delete_transient($k) { global $OPT; unset($OPT['t_' . $k]); }
function get_post_meta($id, $k, $e) { global $META; return isset($META[$id][$k]) ? $META[$id][$k] : ''; }
function update_post_meta($id, $k, $v) { global $META; $META[$id][$k] = $v; } function delete_post_meta($id, $k) { global $META; unset($META[$id][$k]); }
function wp_slash($v) { return $v; } function wp_strip_all_tags($t) { return trim(strip_tags($t)); } function wp_json_encode($x, $o = 0) { return json_encode($x, $o); }
function wc_prices_include_tax() { global $STEUER; return $STEUER; } $STEUER = true;
function wp_get_attachment_url($id) { return 'https://opapeters.de/wp-content/uploads/bild' . $id . '.jpg'; } function get_term($k) { return (object) array('name' => 'Eistorten'); }
class WP_Error {} function is_wp_error($x) { return $x instanceof WP_Error; }
function get_posts($a) { global $META; $r = array(); foreach ($META as $id => $m) { if (isset($m[$a['meta_key']])) { $r[] = $id; } } return $r; }
class P {
    public $id, $typ, $d, $kinder = array(), $eltern = 0;
    function __construct($id, $typ, $d) { $this->id = $id; $this->typ = $typ; $this->d = $d + array('name' => '', 'text' => '', 'preis' => '', 'angebot' => '', 'status' => 'publish', 'attr' => array(), 'bild' => 0); }
    function get_id() { return $this->id; } function is_type($t) { return $this->typ === $t; } function get_children() { return $this->kinder; } function get_parent_id() { return $this->eltern; }
    function get_name() { return $this->d['name']; } function get_description() { return $this->d['text']; } function get_regular_price() { return $this->d['preis']; } function get_sale_price() { return $this->d['angebot']; }
    function get_status() { return $this->d['status']; } function get_attributes() { return $this->d['attr']; } function get_image_id() { return $this->d['bild']; } function get_category_ids() { return array(1); }
    function set_name($v) { $this->d['name'] = $v; } function set_description($v) { $this->d['text'] = $v; } function set_regular_price($v) { $this->d['preis'] = $v; }
    function save() { global $W, $SPEICHERN, $KAPUTT; if ($KAPUTT === $this->id) { throw new RuntimeException('geheim'); } $W[$this->id] = clone $this; $SPEICHERN++; }
}
$KAPUTT = 0;
$W = array(
    101 => new P(101, 'variable', array('name' => 'Torte Eins', 'text' => '<p>Alter  Text</p>', 'bild' => 7)),
    1011 => new P(1011, 'variation', array('name' => '15 cm', 'preis' => '30', 'attr' => array('15 cm'))), 1012 => new P(1012, 'variation', array('name' => '20 cm', 'preis' => '39.00', 'attr' => array('20 cm'))),
    201 => new P(201, 'simple', array('name' => 'Pralinenbox', 'preis' => '45', 'text' => 'Box')), 999 => new P(999, 'simple', array('name' => 'Fremdes Produkt', 'preis' => '5')));
$W[101]->kinder = array(1011, 1012); $W[1011]->eltern = $W[1012]->eltern = 101;
function wc_get_product($id) { global $W; return isset($W[$id]) ? clone $W[$id] : false; }
function wc_get_products($a) { global $W; return array_values(array_filter($W, function ($p) use ($a) { return in_array($p->typ, $a['type'], true); })); }
function wc_delete_product_transients($id) {}
function wp_remote_post($url, $a) {
    global $NETZ, $GESENDET;
    if ($NETZ === 'aus') { return new WP_Error(); }
    $GESENDET = $a['body'];
    $c = curl_init($url); $kopf = array(); foreach ($a['headers'] as $k => $v) { $kopf[] = "$k: $v"; }
    $h = array();
    curl_setopt_array($c, array(CURLOPT_POST => true, CURLOPT_POSTFIELDS => $a['body'], CURLOPT_HTTPHEADER => $kopf, CURLOPT_RETURNTRANSFER => true, CURLOPT_PROXY => '',
        CURLOPT_HEADERFUNCTION => function ($c, $z) use (&$h) { $t = explode(':', $z, 2); if (isset($t[1])) { $h[strtolower(trim($t[0]))] = trim($t[1]); } return strlen($z); }));
    $b = curl_exec($c);
    if ($NETZ === 'verfaelscht') { $b = str_replace('"preis_cent"', '"preis_cenT"', $b); }
    return array('code' => curl_getinfo($c, CURLINFO_RESPONSE_CODE), 'body' => $b, 'h' => $h);
}
function wp_remote_retrieve_response_code($a) { return $a['code']; } function wp_remote_retrieve_body($a) { return $a['body']; } function wp_remote_retrieve_header($a, $k) { return isset($a['h'][$k]) ? $a['h'][$k] : ''; }
require dirname(__DIR__) . '/wordpress/opa-peters-shopabgleich/opa-peters-shopabgleich.php';

$ok = 0; $n = 0;
function pruefe($nr, $text, $b, $d = '') { global $ok, $n; $n++; $ok += $b ? 1 : 0; echo ($b ? '  OK   ' : '  FEHLER ') . "$nr $text" . ($b ? '' : '  [' . json_encode($d, JSON_UNESCAPED_UNICODE) . ']') . "\n"; }
function zentrale($was) { fwrite(STDOUT, "@@$was\n"); fflush(STDOUT); return json_decode(trim(fgets(STDIN)), true); }      // das Python-Programm führt es aus
$A = 'OPSA_Abgleich';

zentrale('grund');
$r = $A::lauf();
pruefe('S1', 'erster Abruf gelingt, Schalter aus: nichts geändert', $r === true && $SPEICHERN === 0 && $A::regeln()['revision'] >= 1, $r);
pruefe('S2', 'Zentrale kennt den Katalog und meldet „ausstehend“', zentrale('stand') === array('lage' => 'ausstehend', 'katalog' => 3));
pruefe('S3', 'keine Kundendaten in der Anfrage, nur bekannte Felder', array_keys(json_decode($GESENDET, true)['katalog'][0]) === array('wp_id', 'name', 'status', 'preis_cent', 'beschreibung', 'bild_url', 'kategorien', 'varianten'));
update_option($A::SCHALTER, '1');
$r = $A::lauf();
pruefe('S4', 'eingeschaltet: Preis je Größe, Beschreibung und Bildtext übernommen', $r === true && $W[1012]->d['preis'] === '38.00' && $W[1011]->d['preis'] === '30' && $W[101]->d['text'] === 'Neuer Text' && $META[7]['_wp_attachment_image_alt'] === 'Bild der Torte', $W[1012]->d);
pruefe('S5', 'nicht freigegebenes und fremdes Produkt unberührt, nichts neu angelegt', $W[201]->d['preis'] === '45' && $W[999]->d['preis'] === '5' && count($W) === 5);
pruefe('S6', 'Ergebnis sofort gemeldet: aktuell', zentrale('stand')['lage'] === 'aktuell');
$v = $SPEICHERN; $A::lauf();
pruefe('S7', 'zweiter Lauf ohne Änderung schreibt nichts', $SPEICHERN === $v);
$NETZ = 'aus'; $rev = $A::regeln()['revision']; zentrale('preis');
$r = $A::lauf();
pruefe('S8', 'Ausfall: Meldung, alter Stand gilt weiter', is_string($r) && $A::regeln()['revision'] === $rev && $W[1012]->d['preis'] === '38.00');
$NETZ = 'verfaelscht'; $r = $A::lauf();
pruefe('S9', 'verfälschte Antwort verworfen', strpos((string) $r, 'Unterschrift') !== false && $A::regeln()['revision'] === $rev, $r);
$NETZ = 'an'; $A::lauf();
pruefe('S10', 'nach dem Ausfall nachgeholt', $W[1012]->d['preis'] === '41.00' && $W[1011]->d['preis'] === '33.00', $W[1012]->d);
$W[1012]->d['angebot'] = '35'; zentrale('preis2'); $A::lauf();
pruefe('S11', 'Angebotspreis blockiert nur diese Größe; Grund in der Zentrale sichtbar', $W[1012]->d['preis'] === '41.00' && $W[1011]->d['preis'] === '34.00' && zentrale('stand')['lage'] === 'fehler', $A::stand());
$W[1012]->d['angebot'] = ''; $KAPUTT = 1012; $A::lauf();
pruefe('S12', 'Speicherfehler: gemeldet ohne Einzelheiten', strpos(json_encode($A::stand()['fehler']), 'geheim') === false && $A::stand()['fehler'], $A::stand());
$KAPUTT = 0; $A::lauf();
pruefe('S13', 'nächster Lauf holt es ohne neue Revision nach', $W[1012]->d['preis'] === '42.00' && zentrale('stand')['lage'] === 'aktuell');
zentrale('saison'); $A::lauf();
$kauf = function ($id) use ($A) { return $A::kaufbar(true, wc_get_product($id)); };
pruefe('S14', 'Saison: vorher und nachher ausgeblendet, an beiden Grenztagen sichtbar', array($A::ausgeblendet('2030-05-31'), $A::ausgeblendet('2030-06-01'), $A::ausgeblendet('2030-08-31'), $A::ausgeblendet('2030-09-01')) === array(array(101), array(), array(), array(101)));
pruefe('S15', 'außerhalb der Saison nicht kaufbar, auch nicht über die einzelne Größe; anderes Produkt schon', !$kauf(101) && !$kauf(1012) && $kauf(201) && !$A::sichtbar(true, 101) && $A::sichtbar(true, 999));
pruefe('S15b', 'Produktseite über alten Link bietet keine Größen an', !$A::groesse_sichtbar(true, 1012, 101) && $A::groesse_sichtbar(true, 2011, 201) && !$A::groesse_sichtbar(false, 2011, 201));
pruefe('S16', 'Plugin gibt nie etwas frei, was WooCommerce sperrt', $A::kaufbar(false, wc_get_product(201)) === false);
$W[101]->d['name'] = 'Torte Eins'; $STEUER = false; $f = array(); $W[1011]->d['preis'] = '1'; $a = $A::aenderungen($A::regeln()['daten']['produkte'][0], $f);
pruefe('S17', 'Preise ohne Steuer eingestellt: Preis wird nicht übernommen', !$a && strpos($f[0]['text'], 'ohne Steuer') !== false, $f); $STEUER = true; $W[1011]->d['preis'] = '34.00';
$anz = $A::zurueckholen();
pruefe('S18', 'Rückweg: alle Werte wie vor dem Plugin, Schalter aus, wieder kaufbar', $W[1012]->d['preis'] === '39.00' && $W[1011]->d['preis'] === '30' && $W[101]->d['text'] === '<p>Alter  Text</p>' && $META[7]['_wp_attachment_image_alt'] === '' && !$A::eingeschaltet() && $kauf(101), $anz);
echo "$ok/$n\n";
exit($ok === $n ? 0 : 1);
