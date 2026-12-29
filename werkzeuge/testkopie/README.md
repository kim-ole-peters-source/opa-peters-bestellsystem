# Probe der Bestellübertragung auf der Testkopie

`opa-testkopie-probe.php` ist ein Prüfstand für echtes WordPress. Er läuft **nur** in einem Ordner `testkopie3` mit dem Tabellenpräfix `wpstg2_`,
sperrt die echte Zentrale zusätzlich zum „Testkopie-Schutz“, verwendet einen eigenen Schlüssel und nimmt die Sendungen selbst entgegen.

Neben die Datei gehören `snippet-144.php` und `snippet-152.php`: der Code der beiden Snippets der Webseite mit zwei Änderungen,
Ziel `https://opapeters.de/testkopie3/wp-json/tkp/v1/api/webshop-bestellung` und `op_uebergabe_geheimnis` umbenannt (der Prüfstand stellt die Funktion).
Enthält eine der Dateien noch die Adresse der echten Zentrale, wird sie nicht geladen. Nie in den echten Shop einspielen.

`opa-testkopie-probe2.php` (als `opa-testkopie-probe2.zip` zum Hochladen) stellt zusätzlich Regelabgleich und Bestellstand der Zentrale nach, für die Probe von
Shop-Abgleich, Produktübersicht, Warenkorb und Bestelllink. Ebenfalls nur auf `testkopie3`.
