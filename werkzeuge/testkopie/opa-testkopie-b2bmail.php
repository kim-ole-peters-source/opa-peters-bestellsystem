<?php
/*
Plugin Name: OPA PETERS Testkopie: letzte Mail zeigen
Description: Nur für testkopie3. Merkt sich die letzte Mail (die Kopie verschickt keine) und zeigt sie Verwaltern unter admin-post.php?action=tkm_mail (roh=1 zeigt Kopfzeilen).
Version: 1.0
*/
if (!defined('ABSPATH') || 'testkopie3' !== basename(rtrim(ABSPATH, '/'))) { return; }
add_filter('pre_wp_mail', function ($vorher, $a) {
    update_option('tkm_mail', array('to' => $a['to'], 'subject' => $a['subject'], 'headers' => $a['headers'], 'message' => $a['message'], 'zeit' => current_time('mysql')), false);
    return $vorher;
}, 10, 2);
add_action('admin_post_tkm_mail', function () {
    if (!current_user_can('manage_options')) { wp_die('Nein'); }
    $m = get_option('tkm_mail', array());
    if (isset($_GET['roh'])) { unset($m['message']); header('Content-Type: text/plain; charset=UTF-8'); print_r($m); exit; }
    header('Content-Type: text/html; charset=UTF-8');
    echo $m['message'] ?? 'keine Mail';
    exit;
});
