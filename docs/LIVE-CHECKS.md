# Live-Prüfungen (nur mit echter eMark-Node möglich)

Die Mining-Funktion ist **nicht als produktionsreif freigegeben**. Diese App ist neu (0.1.0). **Bisher wurde nichts gegen eine echte eMark-Node gemessen.** Alles in der Doku stammt aus dem Quellcode (emarkproject/eMark, Tag v2.1.1.0, MIT) und aus Tests gegen eine simulierte Node. Sobald die GitHub-Workflows unten gelaufen sind, wird dieses Dokument mit den **tatsächlichen** Ergebnissen ergänzt (nicht vorher).

## 1. Zuerst auf GitHub (kein Pi nötig)
1. Actions → **Node-Image**: baut die Node nativ auf amd64 und arm64 (alter Code, Ubuntu 18.04; ob das kompiliert, ist offen), startet sie, prüft den Genesis-Hash der Hauptkette und die Adress-Kodierung gegen `validateaddress`.
2. Actions → **Testnet gegen echte Node**: zwei verbundene Testnet-Nodes, der Pool findet drei Blöcke, die die Node annehmen muss. Der Regtest der Node ist unbrauchbar (fest eingebaute Mainnet-Prüfpunkte bei Block 111 und 171 lassen im Regtest weder das Ende des Initial Block Download noch Blöcke ab Höhe 111 zu).

## 2. Danach auf dem Gerät (Node synchron, Peers vorhanden)
1. `scripts/gbt_dump.py`: zeigt die rohe Blockvorlage und ob der Pool sie versteht. **Ausgabe schicken**, falls etwas nicht passt.
2. Miner anschließen; Shares prüfen.

| Offen | Status |
|---|---|
| Bau der Node aus dem Quellcode (Ubuntu 18.04, amd64 und arm64) | ungeprüft bis zum ersten Lauf von „Node-Image“ |
| Start der Node, Genesis-Hash (Mainnet `000000bc0ddf…f30e28`) | ungeprüft |
| Adress-Kodierung (`N…`, `D…`) gegen `validateaddress` | im Quellcode gelesen (Versionsbyte 53/30), Gegenprobe ungeprüft |
| Vorlagenform (`getblocktemplate`), Transaktionsformat (nTime, Kommentarfeld), Blockannahme im Testnet | ungeprüft |
| Zeitregeln (Blockzeit ≤ Coinbase-Zeit + 15 s) | aus dem Quellcode gelesen, ungeprüft |
| Mainnet-Sync bis zur Spitze, Dauer auf dem Pi 5, Speicherbedarf | ungemessen |
| Peers: DNS-Seeds und feste Adressen der Node funktionieren | ungeprüft (der Entrypoint trägt keine festen Peers ein; `ADDNODES` setzbar) |
| Reife 80 Blöcke | aus dem Quellcode (`nCoinbaseMaturity`), ungeprüft |
| Start auf dem Pi 5, Docker-Compose-Betrieb, umbrelOS, 5tratumOS | ungetestet |
| Echter Blockfund im Mainnet | **nie** |
| Chance auf einen Blockfund | Schätzung ohne Messung: sehr gering für ein Gerät mit ca. 1 TH/s |
