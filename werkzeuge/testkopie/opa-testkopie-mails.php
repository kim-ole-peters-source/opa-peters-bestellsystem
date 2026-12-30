<?php
/*
Plugin Name: OPA PETERS Testkopie: letzte Mails zeigen
Description: Nur für testkopie3. Merkt sich die letzten sechs Mails (die Kopie verschickt keine). Ansicht für Verwalter: admin-post.php?action=tkm_mails (n=0 ist die neueste, roh=1 zeigt alle Kopfzeilen).
Version: 1.0
*/
if (!defined('ABSPATH') || 'testkopie3' !== basename(rtrim(ABSPATH, '/'))) { return; }
add_filter('pre_wp_mail', function ($vorher, $a) {
    $alle = (array) get_option('tkm_mails', array());
    array_unshift($alle, array('to' => $a['to'], 'subject' => $a['subject'], 'headers' => $a['headers'], 'message' => $a['message'], 'zeit' => current_time('mysql')));
    update_option('tkm_mails', array_slice($alle, 0, 6), false);
    return $vorher;
}, 10, 2);
add_action('admin_post_tkm_mails', function () {
    if (!current_user_can('manage_options')) { wp_die('Nein'); }
    $alle = (array) get_option('tkm_mails', array());
    if (isset($_GET['roh'])) {
        header('Content-Type: text/plain; charset=UTF-8');
        foreach ($alle as &$m) { $m['message'] = strlen($m['message']) . ' Zeichen'; }
        print_r($alle);
        exit;
    }
    header('Content-Type: text/html; charset=UTF-8');
    echo $alle[absint($_GET['n'] ?? 0)]['message'] ?? 'keine Mail';
    exit;
});
