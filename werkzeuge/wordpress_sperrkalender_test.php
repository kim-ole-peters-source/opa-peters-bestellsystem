<?php
/** Lokaler Prüfstand ohne WordPress-Netzzugriff: kleine, gezielte WP/WC-Testdoubles. */
define('ABSPATH', __DIR__);
class WP_Error {
    public $errors = array();
    public function __construct($code='', $msg='', $data=null) { if($code) $this->add($code,$msg); }
    public function add($code,$msg) { $this->errors[$code]=$msg; }
    public function has_errors() { return (bool)$this->errors; }
    public function get_error_message() { return reset($this->errors) ?: ''; }
    public function get_error_code() { return key($this->errors); }
}
class WP_REST_Response {
    public $headers=array(); private $data;
    public function __construct($data) { $this->data=$data; }
    public function get_data() { return $this->data; }
    public function set_data($data) { $this->data=$data; }
    public function header($k,$v) { $this->headers[$k]=$v; }
}
class Anfrage {
    private $params; private $route;
    public function __construct($params, $route='/opsk/v1/monat') {$this->params=$params;$this->route=$route;}
    public function get_param($k){ return $this->params[$k]??null;}
    public function get_route(){ return $this->route; }
}
class OPBM_Central_Booking {
    public static $s = array('product_blocked'=>'','device_blocked'=>'','product_lead'=>5,'device_lead'=>5,'season_start'=>2,'season_end'=>11);
    public static function settings(){ return self::$s; }
}
class TestCart { public $rows=array(); public function get_cart(){return $this->rows;} }
$GLOBALS['wc']=(object)array('cart'=>new TestCart());
$GLOBALS['options']=array(); $GLOBALS['transients']=array(); $GLOBALS['hooks']=array(); $GLOBALS['remote_rows']=array(); $GLOBALS['remote_mode']='ok'; $GLOBALS['calls']=array(); $GLOBALS['secret']='nur-kuenstlicher-schluessel';
function wp_timezone(){ return new DateTimeZone('Europe/Berlin');}
function is_wp_error($x){ return $x instanceof WP_Error;}
function wp_json_encode($x){ return json_encode($x);}
function absint($x){return abs((int)$x);}
function wp_unslash($x){return $x;}
function sanitize_text_field($x){return trim($x);}
function op_uebergabe_geheimnis(){return $GLOBALS['secret'];}
function get_option($k,$default=false){return $GLOBALS['options'][$k]??$default;}
function update_option($k,$v,$autoload=null){$GLOBALS['options'][$k]=$v;return true;}
function get_transient($k){return $GLOBALS['transients'][$k]??false;}
function set_transient($k,$v,$ttl){$GLOBALS['transients'][$k]=$v;}
function add_query_arg($args,$url,$target=null){if(is_string($args))return $target.'?'.http_build_query([$args=>$url]);return $url.'?'.http_build_query($args);}
function wp_remote_retrieve_response_code($r){return $r['status'];}
function wp_remote_retrieve_body($r){return $r['body'];}
function add_action($name,$callback,$priority=10,$arity=1){$GLOBALS['hooks'][$name][]=array($priority,$callback,$arity);}
function add_filter($name,$callback,$priority=10,$arity=1){add_action($name,$callback,$priority,$arity);}
function register_activation_hook($file,$call){}
function register_deactivation_hook($file,$call){}
function WC(){return $GLOBALS['wc'];}
function get_post_meta($id,$key,$single){return $key==='_opr2_pickup_product'&&$id!==999?'yes':'';}
function has_term($slug,$tax,$id){return ($id===11&&$slug==='eistorten')||($id===12&&$slug==='eispralinen')||($id===13&&$slug==='eistonnen');}
function wp_verify_nonce($n,$a){return $n==='valid'&&$a==='opr2_submit';}
function wp_get_referer(){return 'https://opapeters.de/eisvitrinen/';}
function home_url($path){return 'https://opapeters.de'.$path;}
function remove_query_arg($args,$url){return $url;}
function wp_safe_redirect($url){throw new RuntimeException('redirect:'.$url);}
function rest_ensure_response($r){return $r instanceof WP_REST_Response?$r:new WP_REST_Response($r);}
function wp_remote_get($url,$args){
    $GLOBALS['calls'][]=['get',$url,$args]; $mode=$GLOBALS['remote_mode'];
    if($mode==='down')return new WP_Error('timeout','timeout');
    parse_str(parse_url($url, PHP_URL_QUERY),$q);
    $rows=array_values(array_filter($GLOBALS['remote_rows'],function($r)use($q){return $r['datum']>=$q['von']&&$r['datum']<=$q['bis'];}));
    if($mode==='bad_row')$rows[]=['datum'=>$q['von'],'art'=>'unbekannt'];
    if($mode==='bad_format')return ['status'=>200,'body'=>'{"ok":true}'];
    if($mode==='wrong_range')$q['von']='1990-01-01';
    if($mode==='error')return ['status'=>503,'body'=>'{}'];
    return ['status'=>200,'body'=>json_encode(['ok'=>true,'version'=>1,'von'=>$q['von'],'bis'=>$q['bis'],'sperren'=>$rows])];
}
function wp_remote_post($url,$args){
    $GLOBALS['calls'][]=['post',$url,$args];
    if($GLOBALS['remote_mode']==='down')return new WP_Error('timeout','timeout');
    $data=json_decode($args['body'],true);
    $n=count($data['sperren'])+($GLOBALS['remote_mode']==='bad_ack'?1:0);
    return ['status'=>200,'body'=>json_encode(['ok'=>true,'anzahl'=>$n])];
}
require __DIR__.'/../wordpress/opa-peters-sperrkalender/opa-peters-sperrkalender.php';
$anz=0;
function test($name,$ok){global $anz;if(!$ok){fwrite(STDERR,"FEHLER: $name\n");exit(1);}echo 'OK '.(++$anz).' '.$name."\n";}
function nget(){return count(array_filter($GLOBALS['calls'],function($x){return $x[0]==='get';}));}
function lastcall(){return end($GLOBALS['calls']);}
function mod($m){$GLOBALS['remote_mode']=$m;}
function nativ($p,$v){OPBM_Central_Booking::$s['product_blocked']=$p;OPBM_Central_Booking::$s['device_blocked']=$v;}
function z($date,$art){return ['datum'=>$date,'art'=>$art];}
$tag='2027-01-24';$tag2='2027-01-25';$tag3='2027-01-26';
test('Datum: Kalenderfehler und zusätzliche Zeichen abweisen',!OPSK_Verbindung::datum('2027-02-29')&&!OPSK_Verbindung::datum('2027-01-24x')&&OPSK_Verbindung::datum('2028-02-29'));
test('Leere native Liste ist gültiges leeres Abbild',OPSK_Verbindung::native_zeilen()===[]);
nativ("$tag\r\n$tag\n",$tag2);
$rows=OPSK_Verbindung::native_zeilen();
test('Native Produktsperre plus Gerätesperre, kein doppelter Tag',count($rows)===5&&in_array(z($tag,'torte'),$rows,true)&&in_array(z($tag2,'vitrine'),$rows,true));
test('Native Sperre gilt produktbezogen',OPSK_Verbindung::gesperrt($rows,$tag,['praline'])&&!OPSK_Verbindung::gesperrt($rows,$tag,['vitrine']));
$vorher=OPBM_Central_Booking::$s;
test('Sync erfolgreich',OPSK_Verbindung::sync());
[, $url,$args]=lastcall();$body=$args['body'];$payload=json_decode($body,true);
test('Bestehender Schlüssel, exakter Signaturzweck, feste HTTPS-Zieladresse',$url==='https://bestellung.opapeters.de/api/shop/wordpress-sperrtage'&&$args['sslverify']&&$args['redirection']===0&&hash_hmac('sha256',"op-sperrtage-v1\n".$body,$GLOBALS['secret'])===$args['headers']['X-OP-Sperrtage-Signatur']);
test('Native Quelle separat: Abbild enthält nur Sperren, keine Einstellungen oder Kundendaten',array_keys($payload)===['typ','revision','sperren']&&$payload['sperren']===$rows&&OPBM_Central_Booking::$s===$vorher);
mod('bad_ack');test('Falsche Empfangsbestätigung zählt nicht als Erfolg',!OPSK_Verbindung::sync()&&!$GLOBALS['options']['opsk_sync_status']['ok']);mod('ok');
nativ('ungültig','');$anzaufrufe=count($GLOBALS['calls']);test('Ungültige Quelle sendet kein leeres Abbild',!OPSK_Verbindung::sync()&&count($GLOBALS['calls'])===$anzaufrufe);
nativ($tag,$tag2);
$GLOBALS['remote_rows']=[z($tag3,'torte'),z('2027-02-02',''),z('2027-02-05','vitrine')];
test('Native Sperre ohne Zentralabruf wirksam',OPSK_Verbindung::entscheidung($tag,['torte'])==='Abholtag gesperrt');
test('Zentraler Sperrtag für Torte, nicht Praline',OPSK_Verbindung::entscheidung($tag3,['torte'])==='Abholtag gesperrt'&&OPSK_Verbindung::entscheidung($tag3,['praline'])==='')
;
test('Gemischter Warenkorb: eine gesperrte Sorte reicht',OPSK_Verbindung::entscheidung($tag3,['torte','praline'])==='Abholtag gesperrt');
test('Globale zentrale Sperre gilt auch für sonstige Produkte',OPSK_Verbindung::entscheidung('2027-02-02',['sonstiges'])==='Abholtag gesperrt');
test('Native Vitrinen-Rückgabe an gesperrtem Tag abgelehnt',OPSK_Verbindung::entscheidung($tag,['vitrine'],true)==='Rückgabetag gesperrt');
test('Zentrale Vitrinen-Rückgabe an gesperrtem Tag abgelehnt',OPSK_Verbindung::entscheidung('2027-02-04',['vitrine'],true)==='Rückgabetag gesperrt');
test('Vitrinenrückgabe auf freiem Folgetag weiter erlaubt',OPSK_Verbindung::entscheidung('2027-02-06',['vitrine'],true)==='');
nativ('', $tag2);
$GLOBALS['remote_rows'][]=z($tag,'praline');
test('WordPress-Freigabe hebt Zentralsperre nicht auf',OPSK_Verbindung::entscheidung($tag,['praline'])==='Abholtag gesperrt');
nativ($tag,$tag2);$GLOBALS['remote_rows']=[];
test('Zentralfreigabe hebt native Sperre nicht auf',OPSK_Verbindung::entscheidung($tag,['torte'])==='Abholtag gesperrt');
$before=nget();OPSK_Verbindung::entscheidung('2027-03-08',['vitrine'],true,false);OPSK_Verbindung::entscheidung('2027-03-09',['vitrine'],true,false);
test('Vitrinenanzeige teilt Monats-Cache',nget()===$before+1);
OPSK_Verbindung::entscheidung('2027-03-08',['vitrine'],true,true);
test('Finale Bestellprüfung ignoriert Anzeige-Cache',nget()===$before+2);
foreach(['down','bad_row','bad_format','wrong_range','error'] as $m){
    mod($m);test('Bei unsicherer Antwort keine Freigabe: '.$m,is_wp_error(OPSK_Verbindung::entscheidung($tag3,['torte'],false,true)));
}
mod('ok');
$GLOBALS['remote_rows']=[z($tag3,'torte'),z('2027-02-01','vitrine')];$GLOBALS['transients']=[];
$resp=OPSK_Verbindung::monat(new Anfrage(['monat'=>'2027-01','modus'=>'produkt','arten'=>'torte,praline']));
$data=$resp->get_data();test('Monatsanzeige enthält native und interne Sperren',isset($data['gesperrt']->{$tag},$data['gesperrt']->{$tag3})&&$data['ok']===true&&$resp->headers['Cache-Control']==='no-store, max-age=0');
$resp=OPSK_Verbindung::monat(new Anfrage(['monat'=>'2027-01','modus'=>'vitrine']));$data=$resp->get_data();
test('Monatssprung: Rückgabe im Folgemonat berücksichtigt',isset($data['gesperrt']->{'2027-01-31'}));
test('Ungültige Monats-/Produktanfrage abgewiesen',is_wp_error(OPSK_Verbindung::monat(new Anfrage(['monat'=>'2027-99','modus'=>'produkt','arten'=>'torte'])))&&is_wp_error(OPSK_Verbindung::monat(new Anfrage(['monat'=>'2027-01','modus'=>'produkt','arten'=>['torte']]))));
$GLOBALS['wc']->cart->rows=[['product_id'=>11],['product_id'=>12],['product_id'=>999]];
test('Woo-Kategorien bestimmen Sperrarten, andere Waren ignoriert',OPSK_Verbindung::produktarten()===['torte','praline']);
$e=new WP_Error();$_POST=['opr2_pickup_date'=>$tag3];OPSK_Verbindung::checkout([],$e);
test('Checkout lehnt gesperrten Termin vor Kontingent ab',$e->has_errors()&&isset($e->errors['opsk_sperrtag'])&&$GLOBALS['hooks']['woocommerce_after_checkout_validation'][0][0]===19);
$e=new WP_Error();$_POST=['opr2_pickup_date'=>'2027-01-28'];OPSK_Verbindung::checkout([],$e);test('Freier Checkout bleibt unverändert',!$e->has_errors());
mod('down');$e=new WP_Error();OPSK_Verbindung::checkout([],$e);test('Unerreichbare Zentrale blockt statt falscher Bestätigung',isset($e->errors['opsk_verbindung']));mod('ok');
$e=new WP_Error('native','Native Ablehnung');$a=nget();OPSK_Verbindung::checkout([],$e);test('Vorhandener Fehler bleibt bestehen, keine weitere Abfrage',nget()===$a&&count($e->errors)===1);
$_POST=['opr2_nonce'=>'valid','reservation_date'=>$tag];$blocked=false;
try{OPSK_Verbindung::reservierung();}catch(RuntimeException $ex){$blocked=strpos($ex->getMessage(),'redirect:')===0;}
test('Vitrinen-POST vor der Anlage umgeleitet',$blocked&&$GLOBALS['hooks']['admin_post_opr2_submit_reservation'][0][0]===5);
$_POST=['opr2_nonce'=>'bad','reservation_date'=>$tag];$a=nget();OPSK_Verbindung::reservierung();test('Ungültiger Nonce bleibt native Zuständigkeit',nget()===$a);
$r=new WP_REST_Response(['available'=>false,'remaining'=>0,'message'=>'ausgebucht']);$a=nget();
$rr=OPSK_Verbindung::vitrinen_rest($r,null,new Anfrage(['date'=>'2027-01-28'],'/opr2/v1/availability'));
test('Ausgebuchte Vitrine bleibt blockiert, keine zentrale Abfrage',!$rr->get_data()['available']&&nget()===$a);
$r=new WP_REST_Response(['available'=>true,'remaining'=>3,'message'=>'frei']);
$rr=OPSK_Verbindung::vitrinen_rest($r,null,new Anfrage(['date'=>$tag],'/opr2/v1/availability'));
test('Geräte-REST berücksichtigt explizite Rückgabesperre',$rr->get_data()['available']===false&&$rr->get_data()['remaining']===0);
$a=count($GLOBALS['calls']);OPSK_Verbindung::option_geaendert('andere_option');test('Andere WordPress-Optionen unberührt',count($GLOBALS['calls'])===$a);
OPSK_Verbindung::option_geaendert('opbm_central_options');test('Native Sperren werden beim Speichern sofort übertragen',count($GLOBALS['calls'])===$a+1);
test('Native Vorlauf-/Saisonwerte unverändert',OPBM_Central_Booking::$s['product_lead']===5&&OPBM_Central_Booking::$s['device_lead']===5&&OPBM_Central_Booking::$s['season_start']===2&&OPBM_Central_Booking::$s['season_end']===11);
echo "$anz Prüfungen bestanden.\n";
