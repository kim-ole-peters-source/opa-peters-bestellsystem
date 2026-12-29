<?php
/**
 * Plugin Name: OPA PETERS – Probe Shop (nur Testkopie)
 * Description: Prüfstand für Shop-Abgleich, Produktübersicht, Warenkorb und Bestelllink in echtem WordPress. Läuft nur auf der Testkopie und stellt die Zentrale nach.
 * Version: 1.2.0
 * Requires PHP: 7.4
 * Author: OPA PETERS
 *
 * Braucht „Probe Bestellübertragung“ daneben (eigener Schlüssel, Sperre der echten Zentrale). Legt nur mit „Probe“ gekennzeichnete Seiten und Produkte an.
 */
if (!defined('ABSPATH')) { exit; }
if (basename(rtrim(ABSPATH, '/')) !== 'testkopie3' || $GLOBALS['wpdb']->prefix !== 'wpstg2_') { return; }
if (!defined('OPA_PETERS_ZENTRALE')) { define('OPA_PETERS_ZENTRALE', home_url('/wp-json/tkp2/v1')); }       // nie die echte Zentrale

// Dritte Sperre, falls die erste Probe fehlt
add_filter('pre_http_request', function ($vorher, $args, $url) {
    return stripos((string) $url, 'bestellung.opapeters.de') === false ? $vorher : new WP_Error('tkp_gesperrt', 'Probe: echte Zentrale gesperrt');
}, PHP_INT_MAX, 3);

// Künstliche Bestellungen über die echte Kasse: ohne Zahlungsart (Zahlungen bleiben gesperrt), ohne die Anschrift des angemeldeten Kontos zu ändern, nur mit der Probe-Adresse
add_filter('woocommerce_cart_needs_payment', '__return_false', 999);
add_filter('woocommerce_checkout_update_customer_data', '__return_false', 999);
add_action('woocommerce_after_checkout_validation', function ($d, $e) { if ($d['billing_email'] !== 'probe@example.invalid') { $e->add('tkp2', 'Probe: nur mit probe@example.invalid.'); } }, 1, 2);

function tkp2_antwort($anfrage, $zweck, $kopf, $bauen) {
    $roh = $anfrage->get_body();
    if (!function_exists('op_uebergabe_geheimnis')) { return new WP_REST_Response(array('ok' => false), 503); }
    $g = op_uebergabe_geheimnis();
    if (!hash_equals(hash_hmac('sha256', "$zweck\n" . $roh, $g), (string) $anfrage->get_header('x_op_' . $kopf . '_signatur'))) { return new WP_REST_Response(array('ok' => false), 401); }
    if (get_option('tkp_modus', 'ok') !== 'ok') { return new WP_REST_Response(array('ok' => false), 503); }
    $d = json_decode($roh, true);
    $inhalt = wp_json_encode($bauen($d) + array('ok' => true, 'version' => 1, 'nonce' => $d['nonce']));
    header('Content-Type: application/json; charset=utf-8');
    header('X-OP-' . $kopf . '-Antwort: ' . hash_hmac('sha256', str_replace('-v1', '-antwort-v1', $zweck) . "\n" . $d['nonce'] . "\n" . $inhalt, $g));
    echo $inhalt;
    exit;
}

add_action('rest_api_init', function () {
    register_rest_route('tkp2/v1', '/api/shop/wordpress-abgleich', array('methods' => 'POST', 'permission_callback' => '__return_true', 'callback' => function ($a) {
        return tkp2_antwort($a, 'op-shopregeln-v1', 'regeln', function ($d) { update_option('tkp2_gemeldet', array('stand' => $d['stand'], 'katalog' => $d['katalog']), false); return (array) get_option('tkp2_regeln', array()); });
    }));
    register_rest_route('tkp2/v1', '/api/shop/wordpress-bestellstand', array('methods' => 'POST', 'permission_callback' => '__return_true', 'callback' => function ($a) {
        return tkp2_antwort($a, 'op-bestellstand-v1', 'bestellstand', function ($d) { $s = (array) get_option('tkp2_stand', array()); return isset($s[$d['id']]) ? $s[$d['id']] : array('gefunden' => false); });
    }));
});

add_action('admin_menu', function () {
    add_management_page('Probe Shop', 'Probe Shop', 'manage_options', 'tkp2', function () { echo '<div class="wrap"><h1>Probe Shop</h1><p id="tkp2" data-nonce="' . esc_attr(wp_create_nonce('tkp2')) . '">Nur für die Testkopie.</p></div>'; });
});

function tkp2_bestellung($id) {
    $o = wc_get_order($id);
    if (!$o) { return null; }
    $pos = array();
    foreach ($o->get_items() as $k => $p) { $m = array(); foreach ($p->get_meta_data() as $x) { $m[$x->key] = $x->value; } $pos[$k] = array('name' => $p->get_name(), 'menge' => $p->get_quantity(), 'produkt' => $p->get_product_id(), 'variante' => $p->get_variation_id(), 'summe' => $p->get_total() + $p->get_total_tax(), 'meta' => $m); }
    $m = array();
    foreach ($o->get_meta_data() as $x) { if (preg_match('/^_?(op|opr2|opw|opb)/', $x->key)) { $m[$x->key] = $x->value; } }
    $g = array();
    foreach ($o->get_fees() as $f) { $g[] = array($f->get_name(), (float) $f->get_total(), (float) $f->get_total_tax()); }
    return array('id' => $o->get_id(), 'stand' => $o->get_status(), 'summe' => $o->get_total(), 'steuer' => $o->get_total_tax(), 'meta' => $m, 'gebuehren' => $g, 'positionen' => $pos, 'link' => class_exists('OPB_Bestelllink') ? OPB_Bestelllink::link($o) : null,
                 'notizen' => array_map(function ($n) { return wp_strip_all_tags($n->content); }, wc_get_order_notes(array('order_id' => $id))));
}

add_action('wp_ajax_tkp2', function () {
    check_ajax_referer('tkp2');
    if (!current_user_can('manage_options')) { wp_die('', '', array('response' => 403)); }
    global $wpdb;
    $was = sanitize_key($_POST['was'] ?? '');
    $p = json_decode(wp_unslash($_POST['p'] ?? '{}'), true) ?: array();
    $aus = null;
    if ($was === 'lage') {
        $f = apply_filters('pre_http_request', false, array('body' => '', 'headers' => array()), 'https://bestellung.opapeters.de/pruefung');
        $v = array();
        foreach (array('OPSA_Abgleich', 'OPK_Katalog', 'OPW_Warenkorb', 'OPB_Bestelllink', 'OPBU_Uebertragung', 'OPR2_Capacity') as $k) { $v[$k] = !class_exists($k) ? null : (defined($k . '::VERSION') ? constant($k . '::VERSION') : 'da'); }
        $aus = array('sperre' => is_wp_error($f) ? $f->get_error_code() : 'OFFEN', 'zentrale' => OPA_PETERS_ZENTRALE, 'klassen' => $v, 'wp' => get_bloginfo('version'), 'wc' => WC_VERSION, 'php' => PHP_VERSION, 'theme' => wp_get_theme()->get('Name'),
            'mit_steuer' => wc_prices_include_tax(), 'kasse' => wc_get_page_id('checkout'), 'kasse_block' => has_block('woocommerce/checkout', wc_get_page_id('checkout')), 'warenkorb_block' => has_block('woocommerce/cart', wc_get_page_id('cart')),
            'optionen' => array_map('get_option', array('opw_modus' => 'opw_modus', 'opw_mehrere_tage' => 'opw_mehrere_tage', 'opsa_anwenden' => 'opsa_anwenden', 'opb_modus' => 'opb_modus')), 'gastkasse' => get_option('woocommerce_enable_guest_checkout'));
    } elseif ($was === 'produkte') {
        $aus = array();
        foreach (OPSA_Abgleich::katalog() as $k) { unset($k['beschreibung'], $k['bild_url']); $o = wc_get_product($k['wp_id']); $k += array('kaufbar' => $o->is_purchasable(), 'sichtbar' => $o->is_visible(), 'da' => $o->is_in_stock(), 'adresse' => $o->get_permalink(), 'art' => $o->get_type(), 'kat' => wp_get_post_terms($k['wp_id'], 'product_cat', array('fields' => 'slugs')),
            'merkmale' => $o->is_type('variable') ? array_map(function ($i) { return wc_get_product($i)->get_variation_attributes(); }, $o->get_children()) : null); $aus[] = $k; }
    } elseif ($was === 'gemeldet') { $aus = get_option('tkp2_gemeldet');
    } elseif ($was === 'regeln') { update_option('tkp2_regeln', $p, false); delete_transient('opsa_laeuft'); $aus = OPSA_Abgleich::lauf();
    } elseif ($was === 'aendern') {                                                                                // nachgestellte Zentrale: ein Produkt ändern, neue Fassung, holen
        $r = get_option('tkp2_regeln'); $r['revision']++; $r['fingerabdruck'] = hash('sha256', $r['revision'] . wp_json_encode($p));
        foreach ($r['regeln']['produkte'] as &$e) { if ((int) $e['wp_id'] === (int) $p['wp_id']) { $e = array_replace_recursive($e, $p['werte']); } } unset($e);
        update_option('tkp2_regeln', $r, false); delete_transient('opsa_laeuft'); $aus = array('lauf' => OPSA_Abgleich::lauf(), 'stand' => OPSA_Abgleich::stand());
    } elseif ($was === 'zurueck') { $aus = OPSA_Abgleich::zurueckholen();
    } elseif ($was === 'stand') { $s = (array) get_option('tkp2_stand', array()); $s[(int) $p['id']] = $p['stand']; update_option('tkp2_stand', $s, false); delete_transient('opb_stand_' . (int) $p['id']);
    } elseif ($was === 'option') {
        if (in_array($p['name'], array('opw_modus', 'opw_mehrere_tage', 'opsa_anwenden', 'opb_modus'), true)) { update_option($p['name'], (string) $p['wert']); $aus = get_option($p['name']); }
    } elseif ($was === 'seite') {
        $da = get_page_by_path($p['slug']);
        if (strpos($p['slug'], 'tkp-') === 0) { $aus = wp_insert_post(array('ID' => $da ? $da->ID : 0, 'post_type' => 'page', 'post_status' => 'publish', 'post_title' => 'Probe ' . $p['titel'], 'post_name' => $p['slug'], 'post_content' => $p['inhalt'])); }
    } elseif ($was === 'produkt') {                                                                               // künstliche Torte mit drei Größen
        $o = new WC_Product_Variable();
        $o->set_name('Probe ' . sanitize_text_field($p['name'])); $o->set_status('publish'); $o->set_catalog_visibility('visible');
        $a = new WC_Product_Attribute(); $a->set_name('Größe'); $a->set_options(array('15 cm', '20 cm')); $a->set_visible(true); $a->set_variation(true);
        $o->set_attributes(array($a)); $t = get_term_by('slug', $p['kat'], 'product_cat'); if ($t) { $o->set_category_ids(array($t->term_id)); }
        $id = $o->save(); $aus = array('id' => $id, 'varianten' => array());
        foreach (array('15 cm' => '35', '20 cm' => '45') as $g => $preis) { $v = new WC_Product_Variation(); $v->set_parent_id($id); $v->set_attributes(array(sanitize_title('Größe') => $g)); $v->set_regular_price($preis); $v->set_status('publish'); $aus['varianten'][] = $v->save(); }
        WC_Product_Variable::sync($id);
    } elseif ($was === 'bestellung') { $aus = tkp2_bestellung((int) $p['id']);
    } elseif ($was === 'status') { $o = wc_get_order((int) $p['id']); if ($o && $o->get_billing_email() === 'probe@example.invalid') { $o->update_status(sanitize_key($p['status']), 'Probe'); } $aus = tkp2_bestellung((int) $p['id']);
    } elseif ($was === 'link') { $o = wc_get_order((int) $p['id']); if ($o) { $p['tun'] === 'sperren' ? OPB_Bestelllink::sperren($o) : OPB_Bestelllink::erneuern($o); } $aus = tkp2_bestellung((int) $p['id']);
    } elseif ($was === 'belegung') { $aus = $wpdb->get_results('SELECT scope, resource_id, booking_date, status, order_id, COUNT(*) n FROM ' . OPR2_Capacity::table() . " WHERE scope LIKE 'opw%' GROUP BY scope, resource_id, booking_date, status, order_id", ARRAY_A);
    } elseif ($was === 'fuellen') {                                                                                // Tag künstlich ausbuchen
        $aus = OPR2_Capacity::allocate('opw_produkt', (int) $p['id'], $p['tag'], (int) $p['menge'], (int) $p['grenze'], 'tkp2-fuellung', 'confirmed');
        $aus = is_wp_error($aus) ? $aus->get_error_code() : $aus;
    } elseif ($was === 'leerfuellen') { $aus = $wpdb->delete(OPR2_Capacity::table(), array('token' => 'tkp2-fuellung'));
    } elseif ($was === 'mail') {                                                                                    // nur ansehen, nichts senden
        $o = wc_get_order((int) $p['id']); $m = WC()->mailer()->get_emails()['WC_Email_Customer_On_Hold_Order']; $m->object = $o; $m->placeholders['{order_number}'] = $o->get_order_number(); $aus = $m->get_content_html();
    }
    wp_send_json(array('ergebnis' => $aus, 'dbfehler' => $wpdb->last_error));
});
