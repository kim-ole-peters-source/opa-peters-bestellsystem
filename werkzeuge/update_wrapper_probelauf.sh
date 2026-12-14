#!/bin/bash
# AP13: Probelauf des Update-Skripts mit Attrappen für systemctl und pip auf einem Entwicklungsrechner (braucht root, legt den Benutzer opatest an,
# räumt NICHT auf). Nie auf dem echten Server ausführen!
set -u
W=/home/claude/opa-peters-bestellsystem/werkzeuge/test_update_wrapper.sh
B=/srv/opa-peters-test
rm -rf $B /tmp/origin /tmp/stub /tmp/dienst_*; id opatest >/dev/null 2>&1 || useradd --system --user-group --home-dir $B/home --no-create-home --shell /usr/sbin/nologin opatest
mkdir -p $B/home $B/daten/update $B/venv/bin $B/app /tmp/stub; chown -R opatest:opatest $B/app $B/venv
chown -R opatest:opatest $B/home $B/daten; chmod 755 $B
ln -s "$(which python3)" $B/venv/bin/python
printf '#!/bin/bash\nexit 0\n' > $B/venv/bin/pip; chmod +x $B/venv/bin/pip
# Herkunft
mkdir /tmp/origin && cd /tmp/origin && git init -q -b main && git config user.email t@t && git config user.name t
mkdir werkzeuge; cp /home/claude/opa-peters-bestellsystem/werkzeuge/schnellsicherung.py werkzeuge/; echo "x" > requirements.txt
echo "print('v1')" > app.py; git add -A; git commit -qm c1; C1=$(git rev-parse HEAD)
echo "print('v2')" > app.py; git commit -qam c2; C2=$(git rev-parse HEAD)
echo "def (" > app.py; git commit -qam c3kaputt; C3=$(git rev-parse HEAD)
echo "print('v4')" > app.py; echo "FEHLTEST" > markierung; git add -A; git commit -qm c4; C4=$(git rev-parse HEAD)
git checkout -q --detach HEAD~0; git branch -q verwaist 2>/dev/null; git checkout -q -b nurlokal; echo z>z; git add z; git commit -qm lokal; CV=$(git rev-parse HEAD); git checkout -q main; git branch -D nurlokal -q
chmod -R a+rX /tmp/origin; chown -R opatest:opatest /tmp/origin
runuser -u opatest -- env HOME=$B/home git clone -q /tmp/origin $B/app
runuser -u opatest -- env HOME=$B/home git -C $B/app checkout -q --detach $C1
# systemctl-Attrappe + Mini-Dienst
cat > /tmp/stub/systemctl <<'EOF'
#!/bin/bash
case "$1" in
  is-active) [ -f /tmp/dienst_pid ] && kill -0 "$(cat /tmp/dienst_pid)" 2>/dev/null; exit $? ;;
  restart|start)
     [ -f /tmp/dienst_pid ] && kill "$(cat /tmp/dienst_pid)" 2>/dev/null; sleep 0.3
     MARK=/srv/opa-peters-test/app/markierung
     if [ -f "$MARK" ]; then exit 0; fi   # simuliert: Stand mit Markierung startet nicht
     python3 - >/dev/null 2>&1 9>&- <<'PY' &
import http.server, os
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(s):
        s.send_response(200); s.end_headers(); s.wfile.write(b"TESTBETRIEB admin login")
    def log_message(*a): pass
open("/tmp/dienst_pid","w").write(str(os.getpid()))
http.server.HTTPServer(("127.0.0.1",8099),H).serve_forever()
PY
     sleep 0.8; exit 0 ;;
esac
exit 0
EOF
chmod +x /tmp/stub/systemctl
export PATH=/tmp/stub:$PATH
echo "C1=$C1 C2=$C2 C3=$C3 C4=$C4 CV=$CV"
echo "--- Test 1: gültiges Update auf C2"; bash $W $C2 2>&1 | tail -4; cat $B/daten/update/stand.json; echo
echo "--- Test 2: kaputtes Programm C3 -> Rückweg"; bash $W $C3 2>&1 | tail -3; cat $B/daten/update/stand.json; echo; runuser -u opatest -- git -C $B/app rev-parse HEAD
echo "--- Test 3: Funktionstest scheitert (C4) -> Rückweg"; bash $W $C4 2>&1 | tail -3; cat $B/daten/update/stand.json; echo; echo "HEAD jetzt: $(runuser -u opatest -- git -C $B/app rev-parse HEAD) (soll $C2)"
echo "--- Test 4: Einschleusung / ungültig"; bash $W "$C2;touch /tmp/PWNED" 2>&1 | tail -1; bash $W "abc" 2>&1 | tail -1; ls /tmp/PWNED 2>&1 | head -1
echo "--- Test 5: Commit ohne Zweig"; bash $W $CV 2>&1 | tail -2
echo "--- Test 6: unbekannter Commit"; bash $W 1111111111111111111111111111111111111111 2>&1 | tail -2
echo "--- Test 7: Anforderungsdatei der Verwaltungsseite"; printf 'aktion=aktualisieren\nsha=%s\nvon=chef@example.invalid\n' $C1 | runuser -u opatest -- tee $B/daten/update/anforderung >/dev/null; bash $W 2>&1 | tail -2; ls $B/daten/update/; cat $B/daten/update/stand.json; echo
echo "--- Test 8: Anforderungsdatei als Verweis (Angriff)"; runuser -u opatest -- ln -s /etc/shadow $B/daten/update/anforderung; bash $W; echo "exit=$?"; runuser -u opatest -- rm -f $B/daten/update/anforderung
echo "--- Test 9: zurück"; bash $W zurueck 2>&1 | tail -2; cat $B/daten/update/stand.json; echo; echo "HEAD: $(runuser -u opatest -- git -C $B/app rev-parse HEAD)"
echo "--- Besitzer der Ergebnisdatei:"; stat -c '%U %a %n' $B/daten/update/*
ls $B/daten/sicherungen | head -3
kill "$(cat /tmp/dienst_pid)" 2>/dev/null
