<?php
/**
 * Plugin Name: OPA PETERS – Bestellübertragung (dauerhaft)
 * Description: Hält jede an die OPA PETERS Zentrale geschickte Bestellung fest, bis die Zentrale den Empfang bestätigt. Wiederholt mit wachsenden Abständen ohne zeitliche Grenze und beantwortet unterschriebene Abgleichsanfragen der Zentrale. Ändert keine Bestellungen, verschickt keine Kundenmails, bucht keine Reservierungen.
 * Version: 1.1.3
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Funktionsweise (ergänzt die bestehende Übergabe, ersetzt sie nicht):
 *
 * 1. Mitschreiben: Jede Sendung, die WordPress an  …/api/webshop-bestellung  schickt (gleich von welchem
 *    Snippet oder Plugin), wird VOR dem Senden unverändert in der Tabelle {prefix}opbu_ausgang gespeichert.
 * 2. Bestätigen: Antwortet die Zentrale mit {"ok": true}, gilt die Sendung als angekommen. Sonst bleibt sie offen.
 * 3. Wiederholen: Offene Sendungen werden erneut geschickt – nach 20 Minuten, dann 40, dann stündlich, ohne Ende,
 *    bis die Zentrale bestätigt (direkt oder über ihren eigenen Abgleich). Höchstens 10 Sendungen je Durchgang.
 * 4. Stornierungen: „Stornieren“ und „Wieder aktivieren“ ändern nur ein Zusatzfeld der Vitrinenreservierung; die bestehende
 *    Übergabe bemerkt das nicht. Das Plugin merkt dann eine normale Übergabe vor (über das vorhandene Snippet) und hält den
 *    Vorgang zusätzlich sofort als offene Sendung fest, ebenso neue Reservierungen und Eistonnen-Anfragen.
 *    Shop-Bestellungen bekommen dabei je Position die Produktnummer von WooCommerce dazu, damit die Zentrale Tagesmengen zählen kann.
 *    Passt etwas nicht eindeutig zusammen, geht die Sendung unverändert raus.
 * 5. Abgleich: Die Zentrale fragt unter /wp-json/opa-peters/v1/abgleich/… nach Bestellungen. Jede Anfrage muss mit
 *    dem gemeinsamen Schlüssel unterschrieben sein (HMAC-SHA256, Zeitstempel ±5 Minuten, Einmal-Kennung);
 *    jede Antwort ist ebenfalls unterschrieben. Ohne gültige Unterschrift gibt es keine Daten.
 *
 * Kein Protokoll dieses Plugins enthält Kundendaten. Gespeichert wird die Sendung nur in der WordPress-Datenbank,
 * in der die Bestellung ohnehin liegt.
 */
final class OPBU_Uebertragung {
    const VERSION = '1.1.3';
    const DB_VERSION = '1';
    const ZIEL_PFAD = '/api/webshop-bestellung';
    const CRON = 'opbu_wiederholen';
    const CRON_TAEGLICH = 'opbu_aufraeumen';
    const KOPF_WIEDERHOLUNG = 'X-OPBU-Wiederholung';
    const NAMENSRAUM = 'opa-peters/v1';
    const PRO_DURCHGANG = 10;
    const MAX_PRO_SEITE = 25;
    const ABSTAENDE = array(20, 40, 60);          // Minuten; danach stündlich, ohne Ende
    const ABSTAND_ABGELEHNT = 360;                // eine von der Zentrale abgelehnte Sendung: alle 6 Stunden
    const NACHBAU_WARTEN = 900;                   // Sekunden: so lange hat die normale Übergabe Vorrang vor dem Nachbauen
    const SICHERN_WARTEN = 3;                     // Minuten: danach schickt das Plugin selbst, falls die normale Übergabe ausblieb
    const ZEITFENSTER = 300;                      // Sekunden Abweichung der Uhren
    const WC_STATUS = array('wc-processing', 'wc-on-hold', 'wc-completed');
    const STORNIERT = array('cancelled', 'storniert');
    const BEITRAGSARTEN = array('opr2_reservation' => array('reservierung', 'OPV-'), 'opkw_eistonne' => array('eistonne', 'OPE-'));

    private static $antwort_rumpf = null;
    private static $zu_sichern = array();

    // ------------------------------------------------------------------ Einrichtung

    public static function tabelle() {
        global $wpdb;
        return $wpdb->prefix . 'opbu_ausgang';
    }

    public static function aktivieren() {
        self::tabelle_anlegen();
        if (!wp_next_scheduled(self::CRON)) { wp_schedule_event(time() + 60, 'opbu_5min', self::CRON); }
        if (!wp_next_scheduled(self::CRON_TAEGLICH)) { wp_schedule_event(time() + 3600, 'daily', self::CRON_TAEGLICH); }
    }

    public static function deaktivieren() {
        // Nur die Zeitpläne. Die Tabelle bleibt: offene Sendungen gehen nie verloren.
        wp_clear_scheduled_hook(self::CRON);
        wp_clear_scheduled_hook(self::CRON_TAEGLICH);
    }

    public static function tabelle_anlegen() {
        global $wpdb;
        $t = self::tabelle();
        $zeichensatz = $wpdb->get_charset_collate();
        $sql = "CREATE TABLE $t (
            id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT,
            quelle VARCHAR(40) NOT NULL,
            fremd_id VARCHAR(100) NOT NULL,
            bestellnummer VARCHAR(100) NOT NULL DEFAULT '',
            bestellart VARCHAR(40) NOT NULL DEFAULT '',
            bestelldatum DATETIME NULL,
            ziel_url TEXT NULL,
            rumpf LONGTEXT NULL,
            signatur VARCHAR(128) NOT NULL DEFAULT '',
            status VARCHAR(20) NOT NULL DEFAULT 'offen',
            versuche INT UNSIGNED NOT NULL DEFAULT 0,
            naechster_versuch DATETIME NULL,
            letzter_code INT NOT NULL DEFAULT 0,
            letzter_fehler VARCHAR(190) NOT NULL DEFAULT '',
            erfasst DATETIME NOT NULL,
            bestaetigt DATETIME NULL,
            ergebnis VARCHAR(20) NOT NULL DEFAULT '',
            PRIMARY KEY  (id),
            UNIQUE KEY quelle_fremd (quelle, fremd_id),
            KEY status_naechster (status, naechster_versuch),
            KEY datum (bestelldatum)
        ) $zeichensatz;";
        if (!function_exists('dbDelta')) { require_once ABSPATH . 'wp-admin/includes/upgrade.php'; }
        dbDelta($sql);
        update_option('opbu_db_version', self::DB_VERSION, false);
    }

    public static function start() {
        if (get_option('opbu_db_version') !== self::DB_VERSION) { self::tabelle_anlegen(); }
        add_filter('cron_schedules', array(__CLASS__, 'zeitplaene'));
        add_filter('http_request_args', array(__CLASS__, 'nummern_mitgeben'), 20, 2);     // läuft vor pre_http_request: mitgeschrieben wird die ergänzte Fassung
        add_filter('pre_http_request', array(__CLASS__, 'vor_dem_senden'), 10, 3);
        add_action('http_api_debug', array(__CLASS__, 'nach_dem_senden'), 10, 5);
        add_action(self::CRON, array(__CLASS__, 'wiederholen'));
        add_action(self::CRON_TAEGLICH, array(__CLASS__, 'aufraeumen'));
        add_action('rest_api_init', array(__CLASS__, 'routen'));
        add_filter('rest_pre_serve_request', array(__CLASS__, 'roh_ausliefern'), 10, 4);
        foreach (array_keys(self::BEITRAGSARTEN) as $typ) { add_action('save_post_' . $typ, array(__CLASS__, 'beitrag_vormerken'), 30, 1); }
        add_action('shutdown', array(__CLASS__, 'vorgemerkte_sichern'), 5);
        add_action('added_post_meta', array(__CLASS__, 'status_geaendert'), 10, 3);
        add_action('updated_post_meta', array(__CLASS__, 'status_geaendert'), 10, 3);
        add_action('admin_menu', array(__CLASS__, 'menue'));
        add_action('admin_post_opbu_jetzt', array(__CLASS__, 'admin_jetzt'));
        add_action('admin_post_opbu_schluessel', array(__CLASS__, 'admin_schluessel'));
        if (!wp_next_scheduled(self::CRON)) { wp_schedule_event(time() + 60, 'opbu_5min', self::CRON); }
    }

    public static function zeitplaene($plaene) {
        $plaene['opbu_5min'] = array('interval' => 300, 'display' => 'Alle 5 Minuten (OPA PETERS Bestellübertragung)');
        return $plaene;
    }

    public static function geheimnis() {
        if (function_exists('op_uebergabe_geheimnis')) {
            $s = op_uebergabe_geheimnis();
            if (is_string($s) && $s !== '') { return $s; }
        }
        if (defined('OPA_PETERS_WEBSHOP_SECRET') && OPA_PETERS_WEBSHOP_SECRET) { return (string) OPA_PETERS_WEBSHOP_SECRET; }
        $s = get_option('opbu_geheimnis', '');
        return is_string($s) ? $s : '';
    }

    public static function jetzt($plus_minuten = 0) {
        return gmdate('Y-m-d H:i:s', time() + 60 * (int) $plus_minuten);   // alle Zeiten der Tabelle in UTC
    }

    // ------------------------------------------------------------------ Mitschreiben

    public static function ist_ziel($url) {
        $pfad = (string) parse_url((string) $url, PHP_URL_PATH);
        return $pfad !== '' && substr(rtrim($pfad, '/'), -strlen(self::ZIEL_PFAD)) === self::ZIEL_PFAD;
    }

    private static function kopf($args, $name) {
        $koepfe = isset($args['headers']) ? $args['headers'] : array();
        if (is_string($koepfe)) {
            foreach (preg_split('/\r\n|\n/', $koepfe) as $zeile) {
                $teile = explode(':', $zeile, 2);
                if (count($teile) === 2 && strcasecmp(trim($teile[0]), $name) === 0) { return trim($teile[1]); }
            }
            return '';
        }
        foreach ((array) $koepfe as $k => $v) {
            if (strcasecmp((string) $k, $name) === 0) { return is_array($v) ? (string) reset($v) : (string) $v; }
        }
        return '';
    }

    /** Ergänzt Produktnummern je Position, nur bei eindeutiger Zuordnung (gleiche Anzahl, je Position gleiche Menge und passender Name). $daten: Objekt aus json_decode. */
    public static function nummern_ergaenzen($daten, $order) {
        $positionen = $order ? array_values($order->get_items()) : array();
        if (!$positionen || !isset($daten->posten) || !is_array($daten->posten) || count($daten->posten) !== count($positionen)) { return false; }
        foreach ($daten->posten as $i => $p) {
            if (!is_object($p) || !isset($p->menge) || !is_numeric($p->menge) || abs((float) $p->menge - (float) $positionen[$i]->get_quantity()) > 0.001) { return false; }
            if (!isset($p->produkt) || !self::gleicher_name($p->produkt, $positionen[$i]->get_name())) { return false; }
        }
        $neu = false;
        foreach ($daten->posten as $i => $p) {
            $o = $positionen[$i];
            foreach (array('wp_produkt_id' => $o->get_product_id(), 'wp_variante_id' => $o->get_variation_id(), 'shop_produkt_id' => $o->get_meta('_op_produkt_id'), 'stueck_je' => $o->get_meta('_op_stueck_je')) as $feld => $wert) {
                if ((int) $wert > 0 && !isset($p->$feld)) { $p->$feld = (int) $wert; $neu = true; }
            }
            $tag = (string) $o->get_meta('_opw_tag');                                     // Abholtag des Artikels aus dem neuen Warenkorb
            if (preg_match('/^\d{4}-\d{2}-\d{2}$/', $tag) && !isset($p->abholdatum)) { $p->abholdatum = $tag; $neu = true; }
            if ($tag !== '' && isset($p->variante) && is_string($p->variante)) {          // die Übergabe hängt den Tag sonst an die Größe an
                $ohne = implode(', ', array_diff(explode(', ', $p->variante), array(implode('.', array_reverse(explode('-', $tag))))));
                if ($ohne !== $p->variante) { $p->variante = $ohne; $neu = true; }
            }
            if (isset($p->gesamtpreis) && (float) $o->get_total_tax() > 0) {               // die Übergabe schickt Artikelpreise netto; die Zentrale soll zeigen, was der Kunde zahlt
                list($p->einzelpreis, $p->gesamtpreis) = self::brutto($o); $neu = true;
            }
        }
        return $neu;
    }

    /** Einzel- und Gesamtpreis einer Position mit Mehrwertsteuer, nach Rabatt. */
    private static function brutto($position) {
        $summe = (float) $position->get_total() + (float) $position->get_total_tax();
        return array(round($summe / max(1, (float) $position->get_quantity()), 2), round($summe, 2));
    }

    /** Der eine Name steckt im anderen: WooCommerce hängt die Größe an, die Übergabe trennt sie ab. */
    private static function gleicher_name($a, $b) {
        $f = function ($t) { return strtolower(trim(html_entity_decode(wp_strip_all_tags((string) $t), ENT_QUOTES, 'UTF-8'))); };
        $a = $f($a); $b = $f($b);
        return $a !== '' && $b !== '' && (strpos($a, $b) !== false || strpos($b, $a) !== false);
    }

    /** Shop-Sendung vor dem Verschicken ergänzen und neu unterschreiben. Im Zweifel oder bei einem Fehler bleibt alles, wie es war. */
    public static function nummern_mitgeben($args, $url) {
        if (!self::ist_ziel($url) || !function_exists('wc_get_order') || empty($args['body']) || !is_string($args['body']) || !isset($args['headers']) || !is_array($args['headers'])
            || self::kopf($args, self::KOPF_WIEDERHOLUNG) !== '') { return $args; }
        try {
            $geheim = self::geheimnis();
            if ($geheim === '' || !hash_equals(hash_hmac('sha256', $args['body'], $geheim), self::kopf($args, 'X-OP-Signatur'))) { return $args; }
            $daten = json_decode($args['body']);
            if (!is_object($daten) || (isset($daten->quelle) && $daten->quelle !== 'webshop') || empty($daten->fremd_id) || !ctype_digit((string) $daten->fremd_id)) { return $args; }
            $order = wc_get_order((int) $daten->fremd_id);
            if (!$order || (isset($daten->bestellnummer) && (string) $daten->bestellnummer !== (string) $order->get_order_number())) { return $args; }
            if (!self::nummern_ergaenzen($daten, $order)) { return $args; }
            $rumpf = wp_json_encode($daten, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
            if (!is_string($rumpf) || $rumpf === '') { return $args; }
            foreach ($args['headers'] as $k => $v) {
                if (strcasecmp((string) $k, 'X-OP-Signatur') === 0) { $args['headers'][$k] = hash_hmac('sha256', $rumpf, $geheim); }
                if (strcasecmp((string) $k, 'Content-Length') === 0) { unset($args['headers'][$k]); }
            }
            $args['body'] = $rumpf;
        } catch (Throwable $e) { return $args; }
        return $args;
    }

    /** Dasselbe für nachgebaute Bestellungen (Felder als Liste). */
    private static function mit_nummern($daten, $order) {
        $o = json_decode((string) wp_json_encode($daten));
        return is_object($o) && self::nummern_ergaenzen($o, $order) ? json_decode((string) wp_json_encode($o), true) : $daten;
    }

    public static function vor_dem_senden($pre, $args, $url) {
        if ($pre !== false || !self::ist_ziel($url)) { return $pre; }
        if (self::kopf($args, self::KOPF_WIEDERHOLUNG) !== '') { return $pre; }
        $rumpf = isset($args['body']) ? $args['body'] : '';
        if (is_string($rumpf) && $rumpf !== '') {
            self::erfassen($rumpf, self::kopf($args, 'X-OP-Signatur'), (string) $url);
        }
        return $pre;   // nie selbst antworten: die Sendung geht ganz normal raus
    }

    /** Statuswechsel einer Vitrinenreservierung: normale Übergabe vormerken (läuft 45 Sekunden später, nie doppelt vorgemerkt). */
    public static function status_geaendert($meta_id, $post_id, $schluessel) {
        if ($schluessel !== '_opr2_status') { return; }
        self::beitrag_vormerken($post_id);
        if (function_exists('op_res_vormerken')) { op_res_vormerken((int) $post_id); }   // prüft selbst Beitragsart und ob schon etwas vorgemerkt ist
    }

    public static function beitrag_vormerken($post_id) {
        self::$zu_sichern[(int) $post_id] = true;
    }

    /**
     * Am Ende der Anfrage (alle Zusatzfelder sind gespeichert) den Vorgang als offene Sendung festhalten. Die normale Übergabe hängt
     * an einem WP-Cron-Eintrag, und der kann verloren gehen, wenn gleichzeitig ein anderer Zeitplan läuft. Kommt sie, bestätigt sie
     * diese Sendung; kommt sie nicht, schickt das Plugin sie nach SICHERN_WARTEN Minuten selbst.
     */
    public static function vorgemerkte_sichern() {
        global $wpdb;
        $ids = array_keys(self::$zu_sichern);
        self::$zu_sichern = array();
        if (!$ids || !function_exists('op_res_daten')) { return; }
        $ziel = defined('OP_UEBERGABE_ZIEL') ? OP_UEBERGABE_ZIEL : '';
        $geheim = self::geheimnis();
        if ($ziel === '' || $geheim === '') { return; }
        foreach ($ids as $id) {
            $post = get_post($id);
            if (!$post || !isset(self::BEITRAGSARTEN[$post->post_type]) || $post->post_status === 'auto-draft') { continue; }
            $daten = op_res_daten($id);
            if (!is_array($daten) || empty($daten['fremd_id'])) { continue; }
            $rumpf = wp_json_encode($daten, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);   // genau wie die normale Übergabe
            if (!self::erfassen($rumpf, hash_hmac('sha256', $rumpf, $geheim), $ziel)) { continue; }
            $wpdb->update(self::tabelle(), array('naechster_versuch' => self::jetzt(self::SICHERN_WARTEN)),
                          array('quelle' => $daten['quelle'], 'fremd_id' => (string) $daten['fremd_id'], 'status' => 'offen'));
        }
    }

    public static function kennung_aus($daten) {
        $quelle = isset($daten['quelle']) && is_string($daten['quelle']) && $daten['quelle'] !== '' ? $daten['quelle'] : 'webshop';
        $fremd = isset($daten['fremd_id']) && $daten['fremd_id'] !== '' ? $daten['fremd_id'] : (isset($daten['bestellnummer']) ? $daten['bestellnummer'] : '');
        return array(substr(sanitize_text_field((string) $quelle), 0, 40), substr(trim((string) $fremd), 0, 100));
    }

    public static function erfassen($rumpf, $signatur, $url) {
        global $wpdb;
        $daten = json_decode($rumpf, true);
        if (!is_array($daten)) { return false; }
        list($quelle, $fremd) = self::kennung_aus($daten);
        if ($fremd === '') { return false; }
        $nummer = isset($daten['bestellnummer']) ? substr((string) $daten['bestellnummer'], 0, 100) : $fremd;
        $datum = self::datum_utc(isset($daten['bestellt_am']) ? $daten['bestellt_am'] : '');
        $t = self::tabelle();
        $vorhanden = $wpdb->get_row($wpdb->prepare("SELECT id, status, rumpf FROM $t WHERE quelle=%s AND fremd_id=%s", $quelle, $fremd), ARRAY_A);
        // Die vorhandene Übergabe schickt Unverändertes stündlich erneut: Bestätigtes bleibt bestätigt.
        if ($vorhanden && $vorhanden['status'] === 'bestaetigt' && $vorhanden['rumpf'] === $rumpf) { return true; }
        $werte = array(
            'bestellnummer' => $nummer, 'bestellart' => self::art_von($daten), 'ziel_url' => $url, 'rumpf' => $rumpf,
            'signatur' => substr((string) $signatur, 0, 128), 'status' => 'offen', 'naechster_versuch' => self::jetzt(self::ABSTAENDE[0]),
        );
        if ($datum) { $werte['bestelldatum'] = $datum; }
        if ($vorhanden) {
            // Neuere Fassung derselben Bestellung (z. B. geändert): neu zustellen
            $werte['versuche'] = 0;
            $wpdb->update($t, $werte, array('id' => (int) $vorhanden['id']));
        } else {
            $werte += array('quelle' => $quelle, 'fremd_id' => $fremd, 'erfasst' => self::jetzt(), 'bestelldatum' => $datum ? $datum : self::jetzt());
            $wpdb->insert($t, $werte);
        }
        if ($quelle === 'webshop' && function_exists('wc_get_order') && ctype_digit($fremd) && wc_get_order((int) $fremd)) {
            update_option('opbu_wc_kennung', 'id', false);
        }
        return true;
    }

    public static function nach_dem_senden($antwort, $art, $klasse, $args, $url) {
        if ($art !== 'response' || !self::ist_ziel($url)) { return; }
        if (self::kopf($args, self::KOPF_WIEDERHOLUNG) !== '') { return; }
        $daten = json_decode(isset($args['body']) && is_string($args['body']) ? $args['body'] : '', true);
        if (!is_array($daten)) { return; }
        list($quelle, $fremd) = self::kennung_aus($daten);
        if ($fremd === '') { return; }
        if (isset($args['blocking']) && $args['blocking'] === false) { return; }   // Antwort unbekannt: bleibt offen, die Zentrale bestätigt beim Abgleich
        self::ergebnis_merken($quelle, $fremd, $antwort, 'direkt', self::stand_von($args['body']));
    }

    /** Kennung der Fassung: Nur die Fassung, die wirklich angekommen ist, darf als bestätigt gelten. */
    public static function stand_von($rumpf) {
        return hash('sha256', (string) $rumpf);
    }

    private static function ergebnis_merken($quelle, $fremd, $antwort, $wie, $stand) {
        global $wpdb;
        $t = self::tabelle();
        $zeile = $wpdb->get_row($wpdb->prepare("SELECT id, status, versuche, rumpf FROM $t WHERE quelle=%s AND fremd_id=%s", $quelle, $fremd), ARRAY_A);
        if (!$zeile) { return; }
        if (self::stand_von($zeile['rumpf']) !== $stand) { return; }   // inzwischen liegt eine neuere Fassung bereit: sie bleibt offen
        if (is_wp_error($antwort)) {
            $code = 0; $fehler = 'Zentrale nicht erreichbar (' . substr($antwort->get_error_code(), 0, 60) . ')';
        } else {
            $code = (int) wp_remote_retrieve_response_code($antwort);
            $inhalt = json_decode((string) wp_remote_retrieve_body($antwort), true);
            if ($code === 200 && is_array($inhalt) && !empty($inhalt['ok'])) {
                $wpdb->update($t, array('status' => 'bestaetigt', 'bestaetigt' => self::jetzt(), 'ergebnis' => $wie, 'letzter_code' => 200,
                                        'letzter_fehler' => '', 'naechster_versuch' => null), array('id' => (int) $zeile['id']));
                return;
            }
            $fehler = 'Antwort ' . $code;
        }
        if ($zeile['status'] === 'bestaetigt') { return; }             // genau diese Fassung ist längst angekommen
        $versuche = (int) $zeile['versuche'] + 1;
        $abgelehnt = ($code === 400 || $code === 401 || $code === 413);
        $warte = $abgelehnt ? self::ABSTAND_ABGELEHNT : self::ABSTAENDE[min($versuche, count(self::ABSTAENDE) - 1)];
        $wpdb->update($t, array('status' => $abgelehnt ? 'abgelehnt' : 'offen', 'versuche' => $versuche, 'letzter_code' => $code,
                                'letzter_fehler' => substr($fehler, 0, 190), 'naechster_versuch' => self::jetzt($warte)), array('id' => (int) $zeile['id']));
    }

    // ------------------------------------------------------------------ Wiederholen

    public static function wiederholen() {
        global $wpdb;
        if (get_transient('opbu_laeuft')) { return 0; }
        set_transient('opbu_laeuft', 1, 240);
        $t = self::tabelle();
        $zeilen = $wpdb->get_results($wpdb->prepare(
            "SELECT id, quelle, fremd_id, ziel_url, rumpf, signatur FROM $t WHERE status IN ('offen','abgelehnt') AND naechster_versuch <= %s AND rumpf <> '' ORDER BY naechster_versuch ASC LIMIT %d",
            self::jetzt(), self::PRO_DURCHGANG), ARRAY_A);
        $n = 0;
        foreach ((array) $zeilen as $z) {
            $sig = $z['signatur'];
            $geheim = self::geheimnis();
            if ($geheim !== '') { $sig = hash_hmac('sha256', $z['rumpf'], $geheim); }
            if ($sig === '' || empty($z['ziel_url'])) { continue; }
            $antwort = wp_remote_post($z['ziel_url'], array(
                'timeout' => 15, 'redirection' => 0, 'sslverify' => true, 'limit_response_size' => 65536,
                'headers' => array('Content-Type' => 'application/json', 'X-OP-Signatur' => $sig, self::KOPF_WIEDERHOLUNG => '1'),
                'body' => $z['rumpf'],
            ));
            self::ergebnis_merken($z['quelle'], $z['fremd_id'], $antwort, 'wiederholung', self::stand_von($z['rumpf']));
            $n++;
            if (is_wp_error($antwort)) { break; }   // Zentrale nicht erreichbar: Rest später, kein Dauerfeuer
        }
        delete_transient('opbu_laeuft');
        return $n;
    }

    public static function aufraeumen() {
        // Nur bestätigte Sendungen nach 90 Tagen verschlanken (Zeile bleibt als Nachweis). Offene bleiben immer vollständig.
        global $wpdb;
        $t = self::tabelle();
        $wpdb->query($wpdb->prepare("UPDATE $t SET rumpf='' WHERE status='bestaetigt' AND bestaetigt < %s", gmdate('Y-m-d H:i:s', time() - 90 * 86400)));
    }

    // ------------------------------------------------------------------ Bestellart

    public static function bestellarten() {
        global $wpdb;
        $arten = array(
            array('schluessel' => 'eistorte', 'name' => 'Eistorten'),
            array('schluessel' => 'eispraline', 'name' => 'Eispralinen'),
            array('schluessel' => 'hochzeitstorte', 'name' => 'Hochzeitseistorten'),
            array('schluessel' => 'eisvitrine', 'name' => 'Eisvitrinen'),
            array('schluessel' => 'eistonne', 'name' => 'Eistonnen'),
            array('schluessel' => 'weitere', 'name' => 'Weitere Bestellungen'),
        );
        $bekannt = wp_list_pluck($arten, 'schluessel');
        $t = self::tabelle();
        foreach ((array) $wpdb->get_col("SELECT DISTINCT bestellart FROM $t") as $a) {
            if ($a !== '' && !in_array($a, $bekannt, true)) { $arten[] = array('schluessel' => $a, 'name' => ucfirst(str_replace('_', ' ', $a))); }
        }
        return apply_filters('opbu_bestellarten', $arten);
    }

    public static function art_von($daten) {
        $quelle = strtolower(isset($daten['quelle']) ? (string) $daten['quelle'] : 'webshop');
        if ($quelle === 'reservierung') { return 'eisvitrine'; }
        if ($quelle === 'eistonne') { return 'eistonne'; }
        if ($quelle !== 'webshop' && $quelle !== '') { return substr(sanitize_key($quelle), 0, 40); }
        $text = '';
        foreach ((array) (isset($daten['posten']) ? $daten['posten'] : array()) as $p) {
            if (is_array($p)) { $text .= ' ' . strtolower((isset($p['produkt']) ? $p['produkt'] : '') . ' ' . (isset($p['variante']) ? $p['variante'] : '')); }
        }
        if (strpos($text, 'hochzeit') !== false) { return 'hochzeitstorte'; }
        if (strpos($text, 'praline') !== false) { return 'eispraline'; }
        if (strpos($text, 'torte') !== false) { return 'eistorte'; }
        return 'weitere';
    }

    private static function datum_utc($wert) {
        $wert = trim((string) $wert);
        if ($wert === '') { return ''; }
        try {
            $d = new DateTimeImmutable($wert, wp_timezone());
            return $d->setTimezone(new DateTimeZone('UTC'))->format('Y-m-d H:i:s');
        } catch (Exception $e) {
            return '';
        }
    }

    private static function tag_grenzen($von, $bis) {
        // Bestelldatum ist ein Kalendertag in Europe/Berlin (wp_timezone); in UTC umrechnen.
        $tz = wp_timezone();
        $a = DateTimeImmutable::createFromFormat('!Y-m-d', $von, $tz);
        $b = DateTimeImmutable::createFromFormat('!Y-m-d', $bis, $tz);
        if (!$a || !$b || $a->format('Y-m-d') !== $von || $b->format('Y-m-d') !== $bis || $a > $b) { return false; }
        if ($b->getTimestamp() - $a->getTimestamp() > 400 * 86400) { return false; }
        $utc = new DateTimeZone('UTC');
        return array($a->setTimezone($utc)->format('Y-m-d H:i:s'), $b->modify('+1 day')->setTimezone($utc)->format('Y-m-d H:i:s'), $a, $b->modify('+1 day'));
    }

    // ------------------------------------------------------------------ Unterschrift

    public static function kanonisch($methode, $route, $parameter, $zeit, $nonce, $rumpf) {
        ksort($parameter, SORT_STRING);
        $teile = array();
        foreach ($parameter as $k => $v) { $teile[] = $k . '=' . $v; }
        return implode("\n", array('op-abgleich-v1', (string) $zeit, $nonce, strtoupper($methode), $route, implode('&', $teile), hash('sha256', (string) $rumpf)));
    }

    public static function pruefen($anfrage) {
        $geheim = self::geheimnis();
        if ($geheim === '') { return new WP_Error('opbu_nicht_eingerichtet', 'Nicht eingerichtet.', array('status' => 503)); }
        $zeit = (string) $anfrage->get_header('x_op_zeit');
        $nonce = (string) $anfrage->get_header('x_op_nonce');
        $sig = (string) $anfrage->get_header('x_op_signatur');
        if (!ctype_digit($zeit) || abs(time() - (int) $zeit) > self::ZEITFENSTER || !preg_match('/^[a-f0-9]{32}$/D', $nonce) || !preg_match('/^[a-f0-9]{64}$/D', $sig)) {
            return new WP_Error('opbu_signatur', 'Nicht berechtigt.', array('status' => 401));
        }
        $parameter = array();
        foreach ((array) $anfrage->get_query_params() as $k => $v) {
            if (!is_scalar($v) || !preg_match('/^[A-Za-z0-9_\-,.:]*$/D', (string) $k . (string) $v)) {
                return new WP_Error('opbu_signatur', 'Nicht berechtigt.', array('status' => 401));
            }
            $parameter[(string) $k] = (string) $v;
        }
        $route = basename((string) $anfrage->get_route());
        $erwartet = hash_hmac('sha256', self::kanonisch($anfrage->get_method(), $route, $parameter, $zeit, $nonce, $anfrage->get_body()), $geheim);
        if (!hash_equals($erwartet, $sig)) { return new WP_Error('opbu_signatur', 'Nicht berechtigt.', array('status' => 401)); }
        if (get_transient('opbu_n_' . $nonce)) { return new WP_Error('opbu_signatur', 'Nicht berechtigt.', array('status' => 401)); }
        set_transient('opbu_n_' . $nonce, 1, 2 * self::ZEITFENSTER);
        return true;
    }

    private static function antwort($anfrage, $daten) {
        $rumpf = wp_json_encode($daten);
        $nonce = (string) $anfrage->get_header('x_op_nonce');
        $r = new WP_REST_Response($daten, 200);
        $r->header('X-OP-Signatur', hash_hmac('sha256', "op-abgleich-antwort-v1\n" . $nonce . "\n" . $rumpf, self::geheimnis()));
        $r->header('Cache-Control', 'no-store, private');
        self::$antwort_rumpf = $rumpf;
        return $r;
    }

    public static function roh_ausliefern($ausgeliefert, $ergebnis, $anfrage, $server) {
        // Genau die unterschriebenen Bytes ausliefern (WordPress würde sonst neu kodieren).
        if (self::$antwort_rumpf === null || strpos((string) $anfrage->get_route(), '/' . self::NAMENSRAUM . '/abgleich/') !== 0) { return $ausgeliefert; }
        echo self::$antwort_rumpf;
        self::$antwort_rumpf = null;
        return true;
    }

    // ------------------------------------------------------------------ Schnittstelle für die Zentrale

    public static function routen() {
        $pruef = array(__CLASS__, 'pruefen');
        register_rest_route(self::NAMENSRAUM, '/abgleich/status', array('methods' => 'GET', 'callback' => array(__CLASS__, 'r_status'), 'permission_callback' => $pruef));
        register_rest_route(self::NAMENSRAUM, '/abgleich/bestellungen', array('methods' => 'GET', 'callback' => array(__CLASS__, 'r_bestellungen'), 'permission_callback' => $pruef));
        register_rest_route(self::NAMENSRAUM, '/abgleich/eintrag', array('methods' => 'GET', 'callback' => array(__CLASS__, 'r_eintrag'), 'permission_callback' => $pruef));
        register_rest_route(self::NAMENSRAUM, '/abgleich/bestaetigen', array('methods' => 'POST', 'callback' => array(__CLASS__, 'r_bestaetigen'), 'permission_callback' => $pruef));
    }

    public static function r_status($anfrage) {
        global $wpdb;
        $t = self::tabelle();
        return self::antwort($anfrage, array(
            'ok' => true, 'version' => self::VERSION, 'bestellarten' => self::bestellarten(),
            'offen' => (int) $wpdb->get_var("SELECT COUNT(*) FROM $t WHERE status IN ('offen','abgelehnt')"),
            'aeltestes_offen' => (string) $wpdb->get_var("SELECT MIN(erfasst) FROM $t WHERE status IN ('offen','abgelehnt')"),
        ));
    }

    private static function eintrag_aus_zeile($z, $mit_dokumenten) {
        $daten = json_decode((string) $z['rumpf'], true);
        $hat = is_array($daten) && !empty($daten['dokumente']);
        if (is_array($daten) && !$mit_dokumenten) { unset($daten['dokumente']); }
        return array('zeile' => (int) $z['id'], 'quelle' => $z['quelle'], 'fremd_id' => $z['fremd_id'], 'bestellnummer' => $z['bestellnummer'], 'bestellart' => $z['bestellart'],
                     'bestelldatum' => $z['bestelldatum'], 'herkunft' => 'uebertragung', 'status_webseite' => $z['status'],
                     'stand' => self::stand_von($z['rumpf']), 'hat_dokumente' => $hat, 'daten' => is_array($daten) ? $daten : null);
    }

    public static function r_bestellungen($anfrage) {
        global $wpdb;
        $t = self::tabelle();
        $seite = max(1, (int) $anfrage->get_param('seite'));
        $pro = min(self::MAX_PRO_SEITE, max(1, (int) ($anfrage->get_param('pro_seite') ? $anfrage->get_param('pro_seite') : 10)));
        if ($anfrage->get_param('modus') === 'offen') {
            // fortlaufend nach Zeilennummer: bestätigte Einträge verschwinden, ohne dass etwas übersprungen wird
            $nach = max(0, (int) $anfrage->get_param('nach'));
            $gesamt = (int) $wpdb->get_var("SELECT COUNT(*) FROM $t WHERE status IN ('offen','abgelehnt') AND rumpf <> ''");
            $zeilen = $wpdb->get_results($wpdb->prepare("SELECT * FROM $t WHERE status IN ('offen','abgelehnt') AND rumpf <> '' AND id > %d ORDER BY id ASC LIMIT %d",
                                                        $nach, $pro), ARRAY_A);
            $eintraege = array();
            foreach ((array) $zeilen as $z) { $eintraege[] = self::eintrag_aus_zeile($z, false); }
            return self::antwort($anfrage, array('ok' => true, 'gesamt' => $gesamt, 'eintraege' => $eintraege));
        }
        $grenzen = self::tag_grenzen((string) $anfrage->get_param('von'), (string) $anfrage->get_param('bis'));
        if (!$grenzen) { return new WP_Error('opbu_zeitraum', 'Zeitraum ungültig.', array('status' => 400)); }
        $schluessel = self::schluessel_im_zeitraum($grenzen);
        $gesamt = count($schluessel);
        $eintraege = array();
        foreach (array_slice($schluessel, ($seite - 1) * $pro, $pro) as $k) {
            $e = self::eintrag_fuer($k[0], $k[1], false);
            if ($e) { $eintraege[] = $e; }
        }
        return self::antwort($anfrage, array('ok' => true, 'seite' => $seite, 'seiten' => max(1, (int) ceil($gesamt / $pro)), 'gesamt' => $gesamt, 'eintraege' => $eintraege));
    }

    /** Alle Vorgänge im Zeitraum als [quelle, fremd_id]: mitgeschriebene Sendungen + Bestellungen/Beiträge, die nie gesendet wurden. */
    public static function schluessel_im_zeitraum($grenzen) {
        global $wpdb;
        $t = self::tabelle();
        $liste = array();
        foreach ((array) $wpdb->get_results($wpdb->prepare("SELECT quelle, fremd_id FROM $t WHERE bestelldatum >= %s AND bestelldatum < %s ORDER BY bestelldatum, id",
                                                           $grenzen[0], $grenzen[1]), ARRAY_A) as $z) {
            $liste[$z['quelle'] . '|' . $z['fremd_id']] = array($z['quelle'], $z['fremd_id']);
        }
        // Nie gesendete Vorgänge erst nach einer Wartezeit nachbauen: Die normale Übergabe startet 45 Sekunden nach dem
        // Speichern und liefert die vollständigen Daten.
        $ende = min($grenzen[3]->getTimestamp(), time() - self::NACHBAU_WARTEN);
        if ($ende <= $grenzen[2]->getTimestamp()) { return array_values($liste); }
        $ende_lokal = (new DateTimeImmutable('@' . $ende))->setTimezone(wp_timezone());
        if (function_exists('wc_get_orders')) {
            $ids = wc_get_orders(array('limit' => 2000, 'return' => 'ids', 'status' => self::WC_STATUS, 'type' => 'shop_order',
                                       'date_created' => $grenzen[2]->getTimestamp() . '...' . ($ende - 1)));
            foreach ((array) $ids as $id) {
                $k = self::wc_kennung((int) $id);
                if ($k !== '' && !isset($liste['webshop|' . $k])) { $liste['webshop|' . $k] = array('webshop', $k); }
            }
        }
        foreach (self::BEITRAGSARTEN as $typ => $info) {
            if (!post_type_exists($typ)) { continue; }
            $ids = get_posts(array('post_type' => $typ, 'post_status' => array('publish', 'private', 'pending', 'future', 'draft'), 'fields' => 'ids', 'numberposts' => 2000,
                                   'date_query' => array(array('after' => $grenzen[2]->format('Y-m-d H:i:s'), 'before' => $ende_lokal->format('Y-m-d H:i:s'), 'inclusive' => false)),
                                   'orderby' => 'date', 'order' => 'ASC', 'suppress_filters' => true));
            foreach ((array) $ids as $id) {
                $k = (string) (int) $id;
                if (!isset($liste[$info[0] . '|' . $k])) { $liste[$info[0] . '|' . $k] = array($info[0], $k); }
            }
        }
        return array_values($liste);
    }

    public static function wc_kennung($order_id) {
        if (get_option('opbu_wc_kennung', 'id') === 'nummer' && function_exists('wc_get_order')) {
            $o = wc_get_order($order_id);
            return $o ? (string) $o->get_order_number() : '';
        }
        return (string) $order_id;
    }

    public static function eintrag_fuer($quelle, $fremd, $mit_dokumenten) {
        global $wpdb;
        $t = self::tabelle();
        $z = $wpdb->get_row($wpdb->prepare("SELECT * FROM $t WHERE quelle=%s AND fremd_id=%s", $quelle, $fremd), ARRAY_A);
        if ($z && $z['rumpf'] !== '') { return self::eintrag_aus_zeile($z, $mit_dokumenten); }
        $daten = null;
        if ($quelle === 'webshop') { $daten = self::wc_nachbauen($fremd); }
        foreach (self::BEITRAGSARTEN as $typ => $info) {
            if ($info[0] === $quelle && post_type_exists($typ) && ctype_digit((string) $fremd)) { $daten = self::beitrag_nachbauen($typ, (int) $fremd); }
        }
        if (!$daten) { return $z ? array('quelle' => $quelle, 'fremd_id' => $fremd, 'bestellnummer' => $z['bestellnummer'], 'herkunft' => 'bestaetigt', 'daten' => null) : null; }
        return array('quelle' => $quelle, 'fremd_id' => $fremd, 'bestellnummer' => $daten['bestellnummer'], 'bestellart' => self::art_von($daten),
                     'bestelldatum' => $daten['bestellt_am'], 'herkunft' => 'nachgebaut', 'hat_dokumente' => false, 'daten' => $daten);
    }

    public static function r_eintrag($anfrage) {
        $e = self::eintrag_fuer(substr((string) $anfrage->get_param('quelle'), 0, 40), substr((string) $anfrage->get_param('fremd_id'), 0, 100), true);
        if (!$e) { return new WP_Error('opbu_unbekannt', 'Nicht vorhanden.', array('status' => 404)); }
        return self::antwort($anfrage, array_merge(array('ok' => true), $e));
    }

    public static function r_bestaetigen($anfrage) {
        global $wpdb;
        $t = self::tabelle();
        $daten = json_decode((string) $anfrage->get_body(), true);
        $n = 0;
        foreach (array_slice((array) (isset($daten['eintraege']) ? $daten['eintraege'] : array()), 0, 100) as $e) {
            if (!is_array($e) || empty($e['fremd_id'])) { continue; }
            $quelle = substr(sanitize_text_field((string) (isset($e['quelle']) ? $e['quelle'] : 'webshop')), 0, 40);
            $fremd = substr((string) $e['fremd_id'], 0, 100);
            $ergebnis = substr(sanitize_key((string) (isset($e['ergebnis']) ? $e['ergebnis'] : 'abgleich')), 0, 20);
            $zeile = $wpdb->get_row($wpdb->prepare("SELECT id, rumpf FROM $t WHERE quelle=%s AND fremd_id=%s", $quelle, $fremd), ARRAY_A);
            $id = $zeile ? (int) $zeile['id'] : 0;
            // Bestätigt wird genau die Fassung, die die Zentrale geholt hat. Kam inzwischen eine neuere, bleibt sie offen.
            if ($zeile && !empty($e['stand']) && (string) $zeile['rumpf'] !== '' && self::stand_von($zeile['rumpf']) !== (string) $e['stand']) { continue; }
            if ($id) {
                $wpdb->update($t, array('status' => 'bestaetigt', 'bestaetigt' => self::jetzt(), 'ergebnis' => $ergebnis, 'naechster_versuch' => null), array('id' => (int) $id));
            } else {
                $wpdb->insert($t, array('quelle' => $quelle, 'fremd_id' => $fremd, 'status' => 'bestaetigt', 'erfasst' => self::jetzt(), 'bestaetigt' => self::jetzt(),
                                        'ergebnis' => $ergebnis, 'rumpf' => ''));   // ohne Bestelldatum: nur Merkeintrag, erscheint in keiner Zeitraumliste
            }
            $n++;
        }
        return self::antwort($anfrage, array('ok' => true, 'bestaetigt' => $n));
    }

    // ------------------------------------------------------------------ Nachbauen (nur für Vorgänge, die nie gesendet wurden)

    private static function meta_suchen($werte, $muster) {
        foreach ($werte as $k => $v) {
            if (is_scalar($v) && (string) $v !== '' && preg_match($muster, (string) $k)) { return (string) $v; }
        }
        return '';
    }

    public static function wc_nachbauen($fremd) {
        if (!function_exists('wc_get_order')) { return null; }
        $order = null;
        if (get_option('opbu_wc_kennung', 'id') === 'nummer' && function_exists('wc_get_orders')) {
            $treffer = wc_get_orders(array('limit' => 1, 'order_number' => $fremd));
            $order = $treffer ? $treffer[0] : null;
        }
        if (!$order && ctype_digit((string) $fremd)) { $order = wc_get_order((int) $fremd); }
        if (!$order || !in_array('wc-' . $order->get_status(), self::WC_STATUS, true)) { return null; }
        $meta = array();
        foreach ($order->get_meta_data() as $m) { $d = $m->get_data(); $meta[$d['key']] = $d['value']; }
        if (function_exists('op_uebergabe_daten')) {        // dieselben Daten wie die normale Übergabe
            $daten = op_uebergabe_daten($order);
            if (is_array($daten) && !empty($daten['fremd_id'])) {
                $daten['fremd_id'] = (string) $fremd;
                if (empty($daten['abholdatum'])) { $daten['abholdatum'] = self::meta_suchen($meta, '/abhol.*dat|pickup.*date|abholtag|_opr2_.*date|termin/i'); }
                $daten['abgleich_nachgebaut'] = true;
                return self::mit_nummern($daten, $order);
            }
        }
        $posten = array();
        foreach ($order->get_items() as $item) {
            $variante = array(); $hinweis = array();
            foreach ($item->get_meta_data() as $m) {
                $d = $m->get_data();
                if (!is_scalar($d['value']) || substr((string) $d['key'], 0, 1) === '_') { continue; }
                if (strpos((string) $d['key'], 'pa_') === 0 || stripos((string) $d['key'], 'variante') !== false || stripos((string) $d['key'], 'größe') !== false) { $variante[] = (string) $d['value']; }
                else { $hinweis[] = $d['key'] . ': ' . $d['value']; }
            }
            $menge = max(1, (float) $item->get_quantity());
            list($einzel, $gesamt) = self::brutto($item);
            $produktart = '';
            $pid = $item->get_product_id();
            foreach (array('eistorten' => 'torte', 'eispralinen' => 'praline', 'eistonnen' => 'tonne') as $slug => $art) {
                if ($pid && has_term($slug, 'product_cat', $pid)) { $produktart = $art; }
            }
            $posten[] = array('produkt' => $item->get_name(), 'variante' => implode(', ', $variante), 'menge' => $menge,
                              'einzelpreis' => $einzel, 'gesamtpreis' => $gesamt,
                              'hinweis' => implode('; ', $hinweis), 'produktart' => $produktart);
        }
        $adresse = trim(implode("\n", array_filter(array($order->get_billing_address_1(), $order->get_billing_address_2(),
                                                         trim($order->get_billing_postcode() . ' ' . $order->get_billing_city())))));
        $erstellt = $order->get_date_created();
        return self::mit_nummern(array(
            'quelle' => 'webshop', 'fremd_id' => (string) $fremd, 'bestellnummer' => (string) $order->get_order_number(),
            'bestellt_am' => $erstellt ? $erstellt->date_i18n('Y-m-d H:i:s') : '',
            'kunde_name' => trim($order->get_billing_first_name() . ' ' . $order->get_billing_last_name()),
            'kunde_email' => (string) $order->get_billing_email(), 'kunde_telefon' => (string) $order->get_billing_phone(), 'kunde_adresse' => $adresse,
            'abholdatum' => self::meta_suchen($meta, '/abhol.*dat|pickup.*date|abholtag|_opr2_.*date|termin/i'),
            'abholzeit' => self::meta_suchen($meta, '/abhol.*zeit|pickup.*time|uhrzeit/i'),
            'standort' => self::meta_suchen($meta, '/standort|location|filiale/i'),
            'summe' => round((float) $order->get_total(), 2), 'waehrung' => (string) $order->get_currency(),
            'zahlart' => (string) $order->get_payment_method_title(), 'zahlstatus' => $order->is_paid() ? 'bezahlt' : 'offen',
            'kundennotiz' => (string) $order->get_customer_note(), 'posten' => $posten, 'abgleich_nachgebaut' => true,
        ), $order);
    }

    public static function beitrag_nachbauen($typ, $id) {
        $post = get_post($id);
        if (!$post || $post->post_type !== $typ || in_array($post->post_status, array('trash', 'auto-draft'), true)) { return null; }
        if (in_array((string) get_post_meta($id, '_opr2_status', true), self::STORNIERT, true)) { return null; }   // nie gesendet und schon storniert
        if (function_exists('op_res_daten')) {              // dieselben Daten wie die normale Übergabe
            $daten = op_res_daten($id);
            if (is_array($daten) && !empty($daten['fremd_id'])) { $daten['abgleich_nachgebaut'] = true; return $daten; }
        }
        $info = self::BEITRAGSARTEN[$typ];
        $meta = array();
        foreach ((array) get_post_meta($id) as $k => $v) {
            $wert = is_array($v) ? reset($v) : $v;
            if (is_scalar($wert) && (substr($k, 0, 1) !== '_' || strpos($k, '_op') === 0)) { $meta[$k] = (string) $wert; }
        }
        return array(
            'quelle' => $info[0], 'fremd_id' => (string) $id, 'bestellnummer' => sprintf('%s%06d', $info[1], $id),
            'bestellt_am' => get_post_time('Y-m-d H:i:s', false, $post),
            'kunde_name' => self::meta_suchen($meta, '/name/i') ?: $post->post_title,
            'kunde_email' => self::meta_suchen($meta, '/mail/i'), 'kunde_telefon' => self::meta_suchen($meta, '/tel|phone/i'),
            'kunde_adresse' => self::meta_suchen($meta, '/adresse|address|strasse|straße/i'),
            'abholdatum' => self::meta_suchen($meta, '/datum|date|tag|von|start/i'), 'abholzeit' => self::meta_suchen($meta, '/zeit|time|uhr/i'),
            'standort' => self::meta_suchen($meta, '/standort|location/i'), 'rueckgabe' => self::meta_suchen($meta, '/rueckgabe|rückgabe|bis|ende|end/i'),
            'summe' => (float) str_replace(',', '.', self::meta_suchen($meta, '/preis|summe|total|price/i')),
            'kundennotiz' => wp_strip_all_tags((string) $post->post_content), 'posten' => array(),
            'felder_webseite' => $meta, 'abgleich_nachgebaut' => true,
        );
    }

    // ------------------------------------------------------------------ Verwaltungsseite (ohne Kundendaten)

    public static function menue() {
        add_management_page('Bestellübertragung', 'Bestellübertragung', 'manage_woocommerce', 'opbu', array(__CLASS__, 'seite'));
    }

    public static function seite() {
        global $wpdb;
        if (!current_user_can('manage_woocommerce')) { return; }
        $t = self::tabelle();
        $offen = $wpdb->get_results("SELECT bestellnummer, bestellart, status, versuche, naechster_versuch, letzter_fehler, erfasst FROM $t WHERE status IN ('offen','abgelehnt') ORDER BY id ASC LIMIT 100", ARRAY_A);
        $zahl = (int) $wpdb->get_var("SELECT COUNT(*) FROM $t WHERE status='bestaetigt'");
        echo '<div class="wrap"><h1>OPA PETERS – Bestellübertragung</h1>';
        echo '<p>Bestätigt von der Zentrale: <strong>' . esc_html($zahl) . '</strong> · noch nicht bestätigt: <strong>' . esc_html(count($offen)) . '</strong></p>';
        if (self::geheimnis() === '') {
            echo '<div class="notice notice-error"><p>Der gemeinsame Schlüssel fehlt. Ohne ihn kann die Zentrale nicht abgleichen.</p></div>';
            echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="opbu_schluessel">';
            wp_nonce_field('opbu_schluessel');
            echo '<input type="password" name="schluessel" class="regular-text" autocomplete="off"> <button class="button">Schlüssel speichern</button></form>';
        }
        echo '<form method="post" action="' . esc_url(admin_url('admin-post.php')) . '"><input type="hidden" name="action" value="opbu_jetzt">';
        wp_nonce_field('opbu_jetzt');
        echo '<p><button class="button button-primary">Offene Sendungen jetzt erneut senden</button></p></form>';
        echo '<table class="widefat striped"><thead><tr><th>Nummer</th><th>Art</th><th>Stand</th><th>Versuche</th><th>Nächster Versuch (UTC)</th><th>Letzter Fehler</th><th>Erfasst (UTC)</th></tr></thead><tbody>';
        foreach ((array) $offen as $z) {
            echo '<tr>';
            foreach (array('bestellnummer', 'bestellart', 'status', 'versuche', 'naechster_versuch', 'letzter_fehler', 'erfasst') as $k) { echo '<td>' . esc_html($z[$k]) . '</td>'; }
            echo '</tr>';
        }
        if (!$offen) { echo '<tr><td colspan="7">Alles übertragen.</td></tr>'; }
        echo '</tbody></table></div>';
    }

    public static function admin_jetzt() {
        if (!current_user_can('manage_woocommerce')) { wp_die('Keine Berechtigung.'); }
        check_admin_referer('opbu_jetzt');
        global $wpdb;
        $t = self::tabelle();
        $wpdb->query($wpdb->prepare("UPDATE $t SET naechster_versuch=%s WHERE status IN ('offen','abgelehnt')", self::jetzt()));
        delete_transient('opbu_laeuft');
        self::wiederholen();
        wp_safe_redirect(admin_url('tools.php?page=opbu'));
        exit;
    }

    public static function admin_schluessel() {
        if (!current_user_can('manage_options')) { wp_die('Keine Berechtigung.'); }
        check_admin_referer('opbu_schluessel');
        $s = isset($_POST['schluessel']) ? trim((string) wp_unslash($_POST['schluessel'])) : '';
        if (strlen($s) >= 32) { update_option('opbu_geheimnis', $s, false); }
        wp_safe_redirect(admin_url('tools.php?page=opbu'));
        exit;
    }
}

register_activation_hook(__FILE__, array('OPBU_Uebertragung', 'aktivieren'));
register_deactivation_hook(__FILE__, array('OPBU_Uebertragung', 'deaktivieren'));
add_action('plugins_loaded', array('OPBU_Uebertragung', 'start'));
