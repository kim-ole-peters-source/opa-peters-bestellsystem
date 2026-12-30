<?php
/**
 * Plugin Name: OPA PETERS – Eistonnen-Anfrage
 * Description: Gestaltet die beiden Mails nach einer Eistonnen-Anfrage (an den Betrieb und die Bestätigung an den Kunden) wie die Mail „Neue Bestellung“ und zeigt dem Kunden nach dem Absenden ein Dankesfenster. Empfänger, Formular und gespeicherte Anfragen bleiben unverändert. Rückweg: Plugin deaktivieren.
 * Version: 1.0.0
 * Requires PHP: 7.4
 * Author: OPA PETERS
 */
if (!defined('ABSPATH')) { exit; }

/*
 * Ablauf: Das Formular verarbeitet weiterhin „OPA PETERS – Kurze Wege“ (opkw_handle_enquiry): prüfen, speichern, zwei
 * Textmails verschicken. Dieses Plugin merkt sich vorher die Angaben und tauscht im Filter „wp_mail“ nur Aussehen, Betreff
 * und Kopfzeilen dieser zwei Mails. Geht dabei etwas schief, geht die bisherige Textmail unverändert raus.
 * Ansicht mit Beispieldaten (nur Verwalter, verschickt nichts):
 * /wp-admin/admin-post.php?action=ope_vorschau und dasselbe mit &mail=kunde
 */
final class OPE_Anfrage {
    const VERSION = '1.0.0';
    const SEITE = 1503;
    const TELEFON = '04151 869636';
    const BETRIEB = 'info@opapeters.de';

    private static $anfrage = null;

    public static function start() {
        add_action('admin_post_opkw_eistonne_submit', array(__CLASS__, 'merken'), 1);
        add_action('admin_post_nopriv_opkw_eistonne_submit', array(__CLASS__, 'merken'), 1);
        add_filter('wp_mail', array(__CLASS__, 'mail'), 30);
        add_action('wp_enqueue_scripts', array(__CLASS__, 'dateien'));
        add_action('wp_footer', array(__CLASS__, 'fenster'));
        add_action('admin_post_ope_vorschau', array(__CLASS__, 'vorschau'));
    }

    /** Merkt sich die Angaben. Geprüft werden sie wie bisher in opkw_handle_enquiry; ohne gültige Anfrage folgt keine Mail. */
    public static function merken() {
        $text = function ($feld) {
            return isset($_POST[$feld]) && is_scalar($_POST[$feld]) ? sanitize_text_field(wp_unslash($_POST[$feld])) : ''; // phpcs:ignore
        };
        self::$anfrage = array(
            'name' => $text('opkw_name'),
            'email' => sanitize_email($text('opkw_email')),
            'telefon' => $text('opkw_phone'),
            'datum' => $text('opkw_date'),
            'tonnen' => absint($text('opkw_units')),
            'becher' => absint($text('opkw_servings')),
            'nachricht' => isset($_POST['opkw_note']) && is_scalar($_POST['opkw_note']) ? sanitize_textarea_field(wp_unslash($_POST['opkw_note'])) : '', // phpcs:ignore
        );
    }

    public static function mail($args) {
        $d = self::$anfrage;
        if (null === $d || !is_array($args) || !is_email($d['email'])) { return $args; }
        $betreff = (string) ($args['subject'] ?? '');
        $betrieb = false !== strpos($betreff, 'Neue Eistonnen-Anfrage');
        if (!$betrieb && false === strpos($betreff, 'Deine Eistonnen-Anfrage ist eingegangen')) { return $args; }
        $puffer = ob_get_level();
        try {
            $html = self::html($d, $betrieb, current_time('timestamp'));
            if ('' === $html) { return $args; }
            $kopf = array('Content-Type: text/html; charset=UTF-8', 'Reply-To: ' . ($betrieb ? $d['email'] : self::BETRIEB));
            $absender = sanitize_email((string) get_option('woocommerce_email_from_address'));
            if (is_email($absender)) { $kopf[] = 'From: OPA PETERS <' . $absender . '>'; }   // wie bei den Bestellmails
            $args['headers'] = $kopf;
            $args['message'] = $html;
            $args['subject'] = $betrieb
                ? 'Neue Eistonnen-Anfrage: ' . $d['name'] . ', ' . self::datum($d['datum'], 'd.m.Y')
                : 'Deine Eistonnen-Anfrage bei OPA PETERS';
        } catch (Throwable $e) {
            while (ob_get_level() > $puffer) { ob_end_clean(); }
            error_log('OPA PETERS Eistonnen-Anfrage: ' . $e->getMessage());
        }
        return $args;
    }

    private static function datum($wert, $form) {
        $tag = DateTimeImmutable::createFromFormat('!Y-m-d', $wert, wp_timezone());
        return $tag ? wp_date($form, $tag->getTimestamp()) : $wert;
    }

    /** Fertige Mail; leer, wenn WooCommerce fehlt. */
    private static function html(array $d, $betrieb, $zeit) {
        if (!function_exists('WC') || !WC()->mailer() || !class_exists('WC_Email')) { return ''; }
        $linie = 'border:0;border-top:1px solid #dcdcde;height:0;margin:28px 0;';
        $grau = 'font-size:14px;color:#787c82;';
        $link = 'color:#405a77;text-decoration:underline;';
        $tel = preg_replace('/[^0-9+]/', '', $d['telefon']);
        // Die Bestätigung geht an eine ungeprüfte Adresse: ein Name mit Link darin wird nicht übernommen.
        $anrede = preg_match('~[/@]|www\.|\.\w{2,}~iu', $d['name']) ? 'Moin,' : 'Moin ' . $d['name'] . ',';
        ob_start();
        do_action('woocommerce_email_header', $betrieb ? 'Neue Eistonnen-Anfrage' : 'Deine Anfrage ist da', null);
        if ($betrieb) : ?>
<p style="margin:0 0 32px;">Du hast eine neue Eistonnen-Anfrage von <?php echo esc_html($d['name']); ?> erhalten:</p>
        <?php else : ?>
<p style="margin:0 0 16px;"><?php echo esc_html($anrede); ?></p>
<p style="margin:0 0 16px;">vielen Dank für deine Anfrage! Wir prüfen, ob dein Wunschtermin frei ist, und melden uns persönlich bei dir.</p>
<p style="margin:0 0 32px;"><strong>Bitte beachte:</strong> Das ist noch keine Reservierung. Fest gebucht ist deine Eistonne erst, wenn wir dir den Termin bestätigt haben.</p>
        <?php endif; ?>
<h2 style="margin:0 0 6px;font-size:20px;"><?php echo $betrieb ? 'Anfrageübersicht' : 'Deine Anfrage'; ?></h2>
<p style="margin:0 0 22px;<?php echo esc_attr($grau); ?>">Eingegangen am <?php echo esc_html(date_i18n('d.m.Y, H:i', $zeit)); ?> Uhr</p>
<table cellspacing="0" cellpadding="0" border="0" width="100%" style="width:100%;border-collapse:collapse;">
<?php foreach (array(
            'Wunschtermin' => self::datum($d['datum'], 'l, d.m.Y'),
            'Eistonnen' => $d['tonnen'] . ' Stück',
            'Eisbecher je Tonne' => (string) $d['becher'],
            'Eisbecher gesamt' => number_format_i18n($d['tonnen'] * $d['becher']),
        ) as $titel => $wert) : ?>
<tr><td valign="top" width="45%" style="padding:7px 12px 7px 0;text-align:left;vertical-align:top;"><?php echo esc_html($titel); ?>:</td><td valign="top" style="padding:7px 0;text-align:right;vertical-align:top;"><strong><?php echo esc_html($wert); ?></strong></td></tr>
<?php endforeach; ?>
</table>
<hr style="<?php echo esc_attr($linie); ?>">
        <?php if ($betrieb) :
            if ('' !== $d['nachricht']) : ?>
<h3 style="margin:0 0 10px;font-size:16px;">Zusätzliche Wünsche</h3>
<p style="margin:0;word-break:break-word;"><?php echo nl2br(esc_html($d['nachricht'])); ?></p>
<hr style="<?php echo esc_attr($linie); ?>">
            <?php endif; ?>
<h3 style="margin:0 0 10px;font-size:16px;">Kontakt</h3>
<p style="margin:0 0 32px;"><?php echo esc_html($d['name']); ?><br><?php
            if ('' !== $tel) { echo '<a style="' . esc_attr($link) . '" href="' . esc_url('tel:' . $tel) . '">' . esc_html($d['telefon']) . '</a><br>'; }
            ?><a style="<?php echo esc_attr($link); ?>" href="<?php echo esc_url('mailto:' . $d['email']); ?>"><?php echo esc_html($d['email']); ?></a></p>
<p style="margin:0 0 24px;<?php echo esc_attr($grau); ?>">Der Kunde hat eine Eingangsbestätigung bekommen, der Termin ist noch nicht zugesagt. Wenn du auf diese Mail antwortest, geht deine Antwort direkt an den Kunden.</p>
        <?php else : ?>
<h3 style="margin:0 0 10px;font-size:16px;">Fragen oder Änderungen?</h3>
<p style="margin:0 0 24px;">Antworte einfach auf diese Mail oder ruf uns an: <a style="<?php echo esc_attr($link); ?>" href="tel:+494151869636"><?php echo esc_html(self::TELEFON); ?></a></p>
<p style="margin:0 0 24px;">Dein OPA PETERS Team</p>
        <?php endif;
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
            'name' => 'Erika Muster', 'email' => 'erika@example.com', 'telefon' => '04151 000000',
            'datum' => wp_date('Y-m-d', time() + 30 * DAY_IN_SECONDS), 'tonnen' => 2, 'becher' => 100,
            'nachricht' => "Gerne Vanille, Schokolade und Erdbeere gemischt.\nWir feiern ab 15 Uhr im Garten.",
        ), 'kunde' !== ($_GET['mail'] ?? ''), current_time('timestamp')); // phpcs:ignore
        exit;
    }

    public static function dateien() {
        if (!is_page(self::SEITE)) { return; }
        wp_enqueue_style('ope-danke', plugins_url('danke.css', __FILE__), array(), self::VERSION);
        wp_enqueue_script('ope-danke', plugins_url('danke.js', __FILE__), array(), self::VERSION, true);
    }

    /** Alle Fenster stehen immer in der Seite; danke.js öffnet je nach Adresse eines. So stört kein Zwischenspeicher. */
    public static function fenster() {
        if (!is_page(self::SEITE)) { return; }
        $anruf = '<a href="tel:+494151869636">' . esc_html(self::TELEFON) . '</a>';
        $alle = array(
            'gesendet' => array('Vielen Dank!', 'Deine Anfrage ist bei uns angekommen.',
                'Wir prüfen deinen Wunschtermin und melden uns persönlich bei dir. Eine Bestätigung deiner Anfrage bekommst du per Mail.',
                'Fest gebucht ist deine Eistonne erst mit unserer Zusage.<br>Du möchtest direkt mit uns sprechen?<br>' . $anruf, 'Alles klar'),
            'gespeichert' => array('Vielen Dank!', 'Deine Anfrage ist gespeichert.',
                'Wir konnten dir aber keine Bestätigung per Mail schicken.',
                'Ruf uns bitte kurz an, damit nichts liegen bleibt:<br>' . $anruf, 'Alles klar'),
            'fehler' => array('Hoppla!', 'Das hat leider nicht geklappt.',
                'Deine Anfrage wurde nicht gesendet. Bitte prüfe deine Angaben und schick sie noch einmal ab.',
                'Klappt es wieder nicht? Ruf uns gerne an:<br>' . $anruf, 'Zurück zum Formular'),
        );
        foreach ($alle as $stand => $t) : ?>
<dialog class="ope" id="ope-<?php echo esc_attr($stand); ?>" aria-labelledby="ope-titel-<?php echo esc_attr($stand); ?>">
<button type="button" class="ope-zu" data-ope-zu aria-label="Fenster schließen">&times;</button>
<div class="ope-streifen" aria-hidden="true"><i></i><i></i><i></i><i></i></div>
<p class="ope-schrift"><?php echo esc_html($t[0]); ?></p>
<h2 id="ope-titel-<?php echo esc_attr($stand); ?>" tabindex="-1"><?php echo esc_html($t[1]); ?></h2>
<p><?php echo esc_html($t[2]); ?></p>
<p class="ope-klein"><?php echo wp_kses($t[3], array('br' => array(), 'a' => array('href' => array()))); ?></p>
<button type="button" class="ope-knopf" data-ope-zu><?php echo esc_html($t[4]); ?></button>
</dialog>
        <?php endforeach;
    }
}
OPE_Anfrage::start();
