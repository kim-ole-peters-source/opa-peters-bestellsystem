<?php
/** Rechnet Fälle aus regelvergleich_test.py mit den WordPress-Rechenregeln nach (JSON hinein, JSON heraus). */
define('ABSPATH', __DIR__);
require dirname(__DIR__) . '/wordpress/opa-peters-shopabgleich/regeln.php';
$aus = array();
foreach (json_decode(stream_get_contents(STDIN), true) as $f) {
    $zeit = new DateTimeImmutable($f['zeit'], new DateTimeZone('Europe/Berlin'));
    $z = OPSA_Regeln::zeilen($f['daten'], $f['korb'], $zeit);
    if ($z === null) { $aus[] = null; continue; }
    $tage = array();
    foreach ($f['tage'] as $t) { $g = OPSA_Regeln::tag_grund($f['daten'], $z, $t, $zeit); $tage[] = $g !== '' ? $g : OPSA_Regeln::mengen_grund($f['daten'], $z, $t, $f['belegt']); }
    $aus[] = array('tage' => $tage, 'rabatte' => OPSA_Regeln::rabatte($f['daten'], $z, $zeit->format('Y-m-d')), 'naechster' => OPSA_Regeln::naechster_tag($f['daten'], $z, $zeit, $f['belegt']));
}
echo json_encode($aus);
