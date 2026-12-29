<?php
/**
 * Plugin Name: OPA PETERS – B2B-Anfrage
 * Description: Gestaltet die Mail, die nach einer B2B-Anfrage beim Betrieb ankommt, wie die Mail „Neue Bestellung“ und zeigt dem Kunden nach dem Absenden ein Dankesfenster. Empfänger, Formularfelder und gespeicherte Übermittlungen bleiben unverändert. Rückweg: Plugin deaktivieren.
 * Version: 1.0.0
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Ablauf: Elementor prüft das Formular und meldet „process“. Dort merkt sich das Plugin die Angaben.
 * Die folgende Mail dieser Anfrage bekommt im Filter „wp_mail“ den neuen Aufbau. Kopf, Fuß und Schriften kommen aus
 * den WooCommerce-Mails, damit beide Mails gleich aussehen. Geht dabei etwas schief, geht die bisherige Mail unverändert raus.
 * Ansicht mit Beispieldaten (nur Verwalter, verschickt nichts): /wp-admin/admin-post.php?action=opb_vorschau
 */
final class OPB_Anfrage {
    const VERSION = '1.0.0';
    const SEITE = 1121;
    const FORMULAR = 'e5b2c701';
    const FELDER = array('firma', 'name', 'email', 'telefon', 'bereich', 'ort', 'bedarf');

    private static $anfrage = null;

    public static function start() {
        add_action('elementor_pro/forms/process', array(__CLASS__, 'merken'), 20, 1);
        add_filter('wp_mail', array(__CLASS__, 'mail'), 30);
        add_action('wp_enqueue_scripts', array(__CLASS__, 'dateien'));
        add_action('wp_footer', array(__CLASS__, 'fenster'));
        add_action('admin_post_opb_vorschau', array(__CLASS__, 'vorschau'));
    }

    public static function merken($record) {
        self::$anfrage = null;
        if (!is_object($record) || self::FORMULAR !== (string) $record->get_form_settings('id')) { return; }
        $daten = array();
        $felder = (array) $record->get('fields');
        foreach (self::FELDER as $id) {
            $feld = isset($felder[$id]) ? (array) $felder[$id] : array();
            $wert = isset($feld['raw_value']) && is_scalar($feld['raw_value']) ? $feld['raw_value'] : ($feld['value'] ?? '');
            $daten[$id] = is_scalar($wert) ? trim((string) $wert) : '';
        }
        if (is_email($daten['email'])) { self::$anfrage = $daten; }
    }

    public static function mail($args) {
        $d = self::$anfrage;
        if (null === $d || !is_array($args) || false === stripos((string) ($args['message'] ?? ''), $d['email'])) { return $args; }
        self::$anfrage = null;
        $puffer = ob_get_level();
        try {
            $html = self::html($d, current_time('timestamp'));
            if ('' === $html) { return $args; }
            $kopf = $args['headers'] ?? array();
            $kopf = is_array($kopf) ? $kopf : explode("\n", str_replace("\r", '', $kopf));
            $neu = array();
            foreach ($kopf as $zeile) {
                if ('' !== trim((string) $zeile) && !preg_match('/^\s*(content-type|reply-to)\s*:/i', $zeile)) { $neu[] = trim($zeile); }
            }
            $neu[] = 'Content-Type: text/html; charset=UTF-8';
            $neu[] = 'Reply-To: ' . sanitize_email($d['email']);
            $args['headers'] = $neu;
            $args['message'] = $html;
            $args['subject'] = 'Neue B2B-Anfrage: ' . self::zeile($d['firma'] ?: $d['name']);
        } catch (Throwable $e) {
            while (ob_get_level() > $puffer) { ob_end_clean(); }
            error_log('OPA PETERS B2B-Anfrage: ' . $e->getMessage());
        }
        return $args;
    }

    private static function zeile($text) {
        return trim(preg_replace('/\s+/u', ' ', wp_strip_all_tags((string) $text)));
    }

    /** Fertige Mail; leer, wenn WooCommerce fehlt. */
    private static function html(array $d, $zeit) {
        if (!function_exists('WC') || !WC()->mailer() || !class_exists('WC_Email')) { return ''; }
        $firma = self::zeile($d['firma']);
        $name = self::zeile($d['name']);
        $linie = 'border:0;border-top:1px solid #dcdcde;height:0;margin:28px 0;';
        $tel = preg_replace('/[^0-9+]/', '', $d['telefon']);
        ob_start();
        do_action('woocommerce_email_header', 'Neue B2B-Anfrage', null);
        ?>
<p style="margin:0 0 32px;">Du hast eine neue B2B-Anfrage von <?php echo esc_html($name . ('' !== $firma ? ' (' . $firma . ')' : '')); ?> erhalten:</p>
<h2 style="margin:0 0 6px;font-size:20px;">Anfrageübersicht</h2>
<p style="margin:0 0 22px;font-size:14px;color:#787c82;">Eingegangen am <?php echo esc_html(date_i18n('d.m.Y, H:i', $zeit)); ?> Uhr</p>
<table cellspacing="0" cellpadding="0" border="0" width="100%" style="width:100%;border-collapse:collapse;">
<?php foreach (array('Unternehmen' => $firma, 'Interesse' => self::zeile($d['bereich']), 'Ort / Region' => self::zeile($d['ort'])) as $titel => $wert) :
            if ('' === $wert) { continue; } ?>
<tr><td valign="top" width="36%" style="padding:7px 12px 7px 0;text-align:left;vertical-align:top;"><?php echo esc_html($titel); ?>:</td><td valign="top" style="padding:7px 0;text-align:right;vertical-align:top;word-break:break-word;"><strong><?php echo esc_html($wert); ?></strong></td></tr>
<?php endforeach; ?>
</table>
<hr style="<?php echo esc_attr($linie); ?>">
<h3 style="margin:0 0 10px;font-size:16px;">Was hat der Kunde vor?</h3>
<p style="margin:0;word-break:break-word;"><?php echo nl2br(esc_html(wp_strip_all_tags($d['bedarf']))); ?></p>
<hr style="<?php echo esc_attr($linie); ?>">
<h3 style="margin:0 0 10px;font-size:16px;">Kontakt</h3>
<p style="margin:0 0 32px;"><?php echo esc_html($name); ?><br><?php
        if ('' !== $firma) { echo esc_html($firma) . '<br>'; }
        if ('' !== $tel) { echo '<a href="' . esc_url('tel:' . $tel) . '">' . esc_html(self::zeile($d['telefon'])) . '</a><br>'; }
        ?><a href="<?php echo esc_url('mailto:' . sanitize_email($d['email'])); ?>"><?php echo esc_html($d['email']); ?></a></p>
<p style="margin:0 0 24px;font-size:14px;color:#787c82;">Wenn du auf diese Mail antwortest, geht deine Antwort direkt an den Kunden.</p>
        <?php
        do_action('woocommerce_email_footer', null);
        $html = (string) ob_get_clean();
        $mail = new WC_Email();
        return $mail->style_inline($html);
    }

    public static function vorschau() {
        if (!current_user_can('manage_options')) { wp_die('Nicht erlaubt.', '', array('response' => 403)); }
        nocache_headers();
        header('Content-Type: text/html; charset=UTF-8');
        echo self::html(array(
            'firma' => 'Café Muster GmbH', 'name' => 'Erika Muster', 'email' => 'erika@example.com', 'telefon' => '04151 000000', 'bereich' => 'Eis für unser Café', 'ort' => 'Schwarzenbek',
            'bedarf' => "Wir möchten ab April sechs Sorten Eis in 5-Liter-Schalen anbieten.\nKönnt ihr uns wöchentlich beliefern?",
        ), current_time('timestamp')); // phpcs:ignore
        exit;
    }

    public static function dateien() {
        if (!is_page(self::SEITE)) { return; }
        wp_enqueue_style('opb-danke', plugins_url('danke.css', __FILE__), array(), self::VERSION);
        wp_enqueue_script('opb-danke', plugins_url('danke.js', __FILE__), array('jquery'), self::VERSION, true);
    }

    public static function fenster() {
        if (!is_page(self::SEITE)) { return; }
        ?>
<dialog class="opb" id="opb-danke" aria-labelledby="opb-titel" data-formular="<?php echo esc_attr(self::FORMULAR); ?>">
<button type="button" class="opb-zu" data-opb-zu aria-label="Fenster schließen">&times;</button>
<div class="opb-streifen" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<p class="opb-schrift">Vielen Dank!</p>
<h2 id="opb-titel" tabindex="-1">Deine Anfrage ist bei uns angekommen.</h2>
<p>Wir melden uns persönlich bei dir und besprechen gemeinsam die nächsten Schritte.</p>
<p class="opb-klein">Du möchtest direkt mit uns sprechen?<br><a href="tel:+494151869636">04151 869636</a></p>
<button type="button" class="opb-knopf" data-opb-zu>Alles klar</button>
</dialog>
        <?php
    }
}
OPB_Anfrage::start();
