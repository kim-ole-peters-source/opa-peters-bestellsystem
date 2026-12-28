<?php
/**
 * Verkaufsregeln der Zentrale in WordPress rechnen: Abholtag, Bestellschluss, Tagesmenge, Mengenrabatt.
 *
 * Reine Rechenfunktionen ohne WordPress und ohne Nebenwirkung. Gegenstück zu shopregeln.py und termine.py; beide müssen dasselbe Ergebnis
 * liefern (werkzeuge/regelvergleich_test.py). Benutzt vom Plugin „Warenkorb mit Abholtermin“.
 *
 * $daten  = „regeln“ aus der Antwort der Zentrale
 * $zeile  = array('wp_id' => Produkt, 'variante' => Variante oder 0, 'menge' => n, 'brutto_cent' => n, 'aktion' => Aktionsnummer oder 0)
 * $zeit   = DateTimeInterface, Uhrzeit in Europe/Berlin       $tag = 'JJJJ-MM-TT'
 */
if (!defined('ABSPATH')) { exit; }

final class OPSA_Regeln {
    const NAMEN = array('torte' => 'Eistorten', 'praline' => 'Eispralinen');

    /** Verknüpft Warenkorbzeilen mit den Angaben der Zentrale. Unbekannte Produkte und abgelaufene Aktionen ergeben null: dann wird nicht geraten. */
    public static function zeilen($daten, $korb, $zeit) {
        $jetzt = $zeit->format('Y-m-d\TH:i');
        $liste = array();
        foreach ($korb as $z) {
            $treffer = null;
            foreach ($daten['produkte'] as $p) { if ((int) $p['wp_id'] === (int) $z['wp_id']) { $treffer = $p; break; } }
            if (!$treffer) { return null; }
            $je = $treffer['stueck'] ? (int) $treffer['stueck'] : 1;
            if (!empty($z['variante'])) {
                $v = null;
                foreach ($treffer['varianten'] as $x) { if ((int) $x['wp_id'] === (int) $z['variante']) { $v = $x; break; } }
                if (!$v) { return null; }
                if ($v['stueck']) { $je = (int) $v['stueck']; }
            }
            $aktion = null;
            if (!empty($z['aktion'])) {
                foreach ($daten['aktionen'] as $a) { if ((int) $a['id'] === (int) $z['aktion'] && in_array($treffer['id'], $a['produkte'], true) && $a['von'] <= $jetzt && $jetzt < $a['bis']) { $aktion = $a; break; } }
                if (!$aktion) { return null; }
            }
            $liste[] = array('id' => $treffer['id'], 'art' => $treffer['art'], 'name' => $treffer['name'], 'vorlauf' => $treffer['vorlauf_tage'], 'stueck_je' => $je,
                'menge' => (int) $z['menge'], 'brutto_cent' => isset($z['brutto_cent']) ? (int) $z['brutto_cent'] : 0, 'aktion' => $aktion);
        }
        return $liste;
    }

    // ------------------------------------------------------------------ Tage (als Text, damit die Zeitumstellung keine Rolle spielt)

    private static function plus($tag, $n) { return (new DateTimeImmutable($tag, new DateTimeZone('UTC')))->modify(($n >= 0 ? '+' : '') . $n . ' days')->format('Y-m-d'); }

    private static function gueltig($tag) {
        return is_string($tag) && preg_match('/^(\d{4})-(\d\d)-(\d\d)$/', $tag, $m) && checkdate((int) $m[2], (int) $m[3], (int) $m[1]);
    }

    /** Abholtag minus Vorlauf, zurückgerechnet auf einen Produktionstag. */
    public static function produktionstag($daten, $art, $tag, $vorlauf) {
        $t = $start = self::plus($tag, -$vorlauf);
        $tage = $daten['produktionstage'];
        $a = $daten['ausnahmen'][$art];
        if (!$tage && !$a['zusatz']) { return $t; }
        for ($i = 0; $i < 120; $i++) {
            $wochentag = (int) (new DateTimeImmutable($t, new DateTimeZone('UTC')))->format('N') - 1;               // Montag = 0 wie in der Zentrale
            if (!in_array($t, $a['frei'], true) && (in_array($t, $a['zusatz'], true) || in_array($wochentag, $tage, true))) { return $t; }
            $t = self::plus($t, -1);
        }
        return $start;
    }

    // ------------------------------------------------------------------ Regeln je Tag: einzelner Tag vor Zeitraum vor Standard

    private static function passend($daten, $typ, $art, $produkt, $tag) {
        $raenge = array(array(), array(), array());
        foreach ($daten['tagesregeln'] as $r) {
            if ($r['typ'] !== $typ || $r['art'] !== $art || $r['produkt_id'] !== $produkt || ($r['von'] !== '' && ($tag < $r['von'] || $tag > $r['bis']))) { continue; }
            $raenge[$r['von'] === '' ? 2 : ($r['von'] === $r['bis'] ? 0 : 1)][] = $r;
        }
        return array_merge($raenge[0], $raenge[1], $raenge[2]);
    }

    /** Tagesgrenze eines Produkts, mit $produkt = null der ganzen Gruppe. null = keine Grenze. */
    public static function grenze($daten, $art, $produkt, $tag) {
        $r = self::passend($daten, 'menge', $art, $produkt, $tag);
        return $r ? $r[0]['menge'] : null;
    }

    /** -> array(Vorlauf in Tagen, Uhrzeit oder '') */
    public static function annahmeschluss($daten, $z, $tag) {
        $vorlauf = $uhr = null;
        foreach (array(array($z['id'], $z['vorlauf']), array(null, $daten['vorlauf'][$z['art']])) as $ebene) {
            foreach (self::passend($daten, 'schluss', $z['art'], $ebene[0], $tag) as $r) {
                if ($vorlauf === null && $r['vorlauf_tage'] !== null) { $vorlauf = (int) $r['vorlauf_tage']; }
                if ($uhr === null && $r['uhrzeit'] !== null) { $uhr = $r['uhrzeit']; }
            }
            if ($vorlauf === null && $ebene[1] !== null && $ebene[1] !== '') { $vorlauf = (int) $ebene[1]; }
        }
        return array((int) $vorlauf, (string) $uhr);
    }

    /** '' = Abholung möglich, sonst der Grund für den Kunden. */
    public static function tag_grund($daten, $zeilen, $tag, $zeit) {
        $heute = $zeit->format('Y-m-d');
        if (!self::gueltig($tag)) { return 'Ungültiges Datum.'; }
        if ($tag > self::plus($heute, (int) $daten['max_tage_voraus'])) { return 'Dieser Tag liegt zu weit in der Zukunft.'; }
        foreach ($zeilen as $z) {
            list($vorlauf, $uhr) = self::annahmeschluss($daten, $z, $tag);
            $pruefungen = array(array($vorlauf, $uhr));
            $a = $z['aktion'];
            if ($a) {
                if (($a['abhol_von'] !== '' && $tag < $a['abhol_von']) || ($a['abhol_bis'] !== '' && $tag > $a['abhol_bis'])) { return '„' . $a['name'] . '“ kann an diesem Tag nicht abgeholt werden.'; }
                if ($a['vorlauf_tage'] !== null || $a['uhrzeit'] !== '') { $pruefungen[] = array(max($vorlauf, (int) $a['vorlauf_tage']), $a['uhrzeit']); }     // nur strenger
            }
            foreach ($pruefungen as $p) {
                foreach ($daten['sperren'] as $s) { if ($s['datum'] === $tag && ($s['art'] === '' || $s['art'] === $z['art'])) { return 'An diesem Tag ist keine Abholung möglich.'; } }
                if ($tag <= $heute) { return 'Dieser Tag liegt nicht in der Zukunft.'; }
                $stichtag = self::produktionstag($daten, $z['art'], $tag, $p[0]);
                if ($stichtag < $heute) { return 'Für diesen Tag ist die Vorlaufzeit schon verstrichen.'; }
                if ($p[1] !== '' && $stichtag === $heute && $zeit->format('H:i') >= $p[1]) { return 'Für diesen Tag war der Bestellschluss heute um ' . $p[1] . ' Uhr.'; }
            }
        }
        return '';
    }

    /** Produkt- und Gruppengrenze gleichzeitig. $belegt = array(tag => array('produkte' => array(id => n), 'arten' => array(art => n))). $nur = nur diese Zeilen bemängeln (gezählt wird immer alles). */
    public static function mengen_grund($daten, $zeilen, $tag, $belegt, $nur = null) {
        $b = isset($belegt[$tag]) ? $belegt[$tag] : array('produkte' => array(), 'arten' => array());
        $produkte = $arten = array();
        foreach ($zeilen as $z) {
            $n = $z['menge'] * $z['stueck_je'];
            $produkte[$z['id']] = array($z, (isset($produkte[$z['id']]) ? $produkte[$z['id']][1] : 0) + $n);
            $arten[$z['art']] = (isset($arten[$z['art']]) ? $arten[$z['art']] : 0) + $n;
        }
        if ($nur !== null) { $produkte = array_intersect_key($produkte, array_flip(array_column($nur, 'id'))); $arten = array_intersect_key($arten, array_flip(array_column($nur, 'art'))); }
        foreach ($produkte as $id => $x) {
            $g = self::grenze($daten, $x[0]['art'], $id, $tag);
            if ($g !== null && (isset($b['produkte'][$id]) ? $b['produkte'][$id] : 0) + $x[1] > $g) { return '„' . $x[0]['name'] . '“ ist in dieser Menge an diesem Tag nicht mehr verfügbar.'; }
        }
        foreach ($arten as $art => $n) {
            $g = self::grenze($daten, $art, null, $tag);
            if ($g !== null && (isset($b['arten'][$art]) ? $b['arten'][$art] : 0) + $n > $g) { return self::NAMEN[$art] . ' sind in dieser Menge an diesem Tag nicht mehr verfügbar.'; }
        }
        return '';
    }

    /** Der nächste Tag, an dem alles zusammen wirklich geht, oder ''. */
    public static function naechster_tag($daten, $zeilen, $zeit, $belegt) {
        $tag = $zeit->format('Y-m-d');
        for ($i = 0; $i < (int) $daten['max_tage_voraus']; $i++) {
            $tag = self::plus($tag, 1);
            if (self::tag_grund($daten, $zeilen, $tag, $zeit) === '' && self::mengen_grund($daten, $zeilen, $tag, $belegt) === '') { return $tag; }
        }
        return '';
    }

    // ------------------------------------------------------------------ Mengenrabatt

    private static function anteile($betraege, $prozent) {
        $punkte = (int) round($prozent * 100);
        $rest = intdiv(array_sum($betraege) * $punkte + 5000, 10000);
        $anteile = $ordnung = array();
        foreach ($betraege as $i => $b) { $anteile[$i] = intdiv($b * $punkte, 10000); $rest -= $anteile[$i]; $ordnung[] = array(-($b * $punkte % 10000), $i); }
        sort($ordnung);
        foreach (array_slice($ordnung, 0, $rest) as $o) { $anteile[$o[1]]++; }
        return $anteile;
    }

    /** Rabatt je Zeile in Cent. Höchste erreichte Stufe, nie addiert. */
    public static function rabatte($daten, $zeilen, $heute) {
        $beste = array();
        foreach ($daten['rabatte'] as $r) {
            if (($r['von'] !== '' && $heute < $r['von']) || ($r['bis'] !== '' && $heute > $r['bis'])) { continue; }
            $betraege = array();
            $menge = 0;
            foreach ($zeilen as $i => $z) {
                if ($z['art'] !== $r['art'] || ($r['produkte'] && !in_array($z['id'], $r['produkte'], true))) { continue; }
                $betraege[$i] = $z['brutto_cent'];
                $menge += $z['menge'] * ($r['einheit'] === 'stueck' ? $z['stueck_je'] : 1);
            }
            if (!$betraege || $menge < $r['ab_menge']) { continue; }
            foreach (self::anteile($betraege, $r['prozent']) as $i => $cent) { if (!isset($beste[$i]) || $r['prozent'] > $beste[$i][0]) { $beste[$i] = array($r['prozent'], $cent); } }
        }
        $ergebnis = array();
        foreach ($zeilen as $i => $z) { $ergebnis[] = isset($beste[$i]) ? $beste[$i][1] : 0; }
        return $ergebnis;
    }

    /** „Noch 3 Stück bis 5 % Mengenrabatt.“ oder '' */
    public static function naechste_stufe($daten, $zeilen, $heute) {
        $beste = null;
        foreach ($daten['rabatte'] as $r) {
            if (($r['von'] !== '' && $heute < $r['von']) || ($r['bis'] !== '' && $heute > $r['bis'])) { continue; }
            $menge = 0;
            foreach ($zeilen as $z) { if ($z['art'] === $r['art'] && (!$r['produkte'] || in_array($z['id'], $r['produkte'], true))) { $menge += $z['menge'] * ($r['einheit'] === 'stueck' ? $z['stueck_je'] : 1); } }
            if ($menge && $menge < $r['ab_menge'] && ($beste === null || $r['ab_menge'] - $menge < $beste[0])) { $beste = array($r['ab_menge'] - $menge, $r['prozent']); }
        }
        return $beste ? 'Noch ' . $beste[0] . ' Stück bis ' . str_replace('.', ',', (string) (float) $beste[1]) . ' % Mengenrabatt.' : '';
    }
}
