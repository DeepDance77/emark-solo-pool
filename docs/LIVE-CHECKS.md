# Live-Prüfungen (nur mit echter eMark-Node möglich)

Die Mining-Funktion ist **nicht als produktionsreif freigegeben**. Diese App ist neu (0.1.0). Gegen eine echte Node geprüft ist bisher **nur, was unter „Gemessen im CI“ steht**; alles andere stammt aus dem Quellcode (emarkproject/eMark, Tag v2.1.1.0, MIT) und aus Tests gegen eine simulierte Node.

## Gemessen im CI (GitHub Actions, 2026-12-23)
- Die Node (v2.1.1.0, `makefile.unix`, Ubuntu 18.04) **baut und startet auf amd64 und arm64** (native GitHub-Runner, nicht der Raspberry Pi). Für arm64 war eine Compiler-Option für das alte LevelDB nötig (siehe `03-node.md`). Der Genesis-Hash der Hauptkette stimmt mit dem Quellcode überein.
- Mit dem echten Entrypoint verband sich die Node im Mainnet mit echten Peers (DNS-Seeds funktionierten) und lud auf amd64 in etwa 40 Sekunden rund 12.500 Blöcke (7 Verbindungen). Der Healthcheck war grün.
- Die Adress-Prüfung des Pools stimmt mit `validateaddress` der echten Node überein (`N…` und `D…` gültig; Adressen anderer Coins und Netze ungültig; normalisierte Adresse gleich).
- **Testnet:** Der Pool fand **drei Blöcke, die die echte Node annahm** (Hash, Höhe, Nonce, nBits, Merkle-Wurzel, Zeit, Hauptkette; Coinbase: eine Ausgabe an die konfigurierte Adresse, Coinbase-Zeit = Blockzeit). Die Fehlerfälle (veränderte Coinbase/Merkle-Wurzel, falsche Nonce, unbekannter Job) wurden abgelehnt, die Blockhöhe blieb unverändert.
- `getblocktemplate` verlangt Peers und das Ende des Initial Block Download; im Testnet reichten zwei verbundene Nodes, der Pool bekam danach eine gültige Vorlage.
- **Einschränkungen:** Testnet-Schwierigkeit (rund 65.000 Hashes je Block), nur 3 Blöcke, keine Transaktionen aus dem Mempool in den Blöcken, kein Version-Rolling, keine echten Miner. Mainnet-Vorlage, echte Difficulty und Reife (80) sind ungemessen.

## 1. Zuerst auf GitHub (kein Pi nötig)
1. Actions → **Node-Image**: baut die Node nativ auf amd64 und arm64 (Ubuntu 18.04), startet sie, prüft den Genesis-Hash der Hauptkette und die Adress-Kodierung gegen `validateaddress`. **Zuletzt grün.**
2. Actions → **Testnet gegen echte Node**: zwei verbundene Testnet-Nodes, der Pool findet drei Blöcke, die die Node annehmen muss. **Zuletzt grün.** Der Regtest der Node ist unbrauchbar (fest eingebaute Mainnet-Prüfpunkte bei Block 111 und 171 lassen im Regtest weder das Ende des Initial Block Download noch Blöcke ab Höhe 111 zu).

## 2. Danach auf dem Gerät (Node synchron, Peers vorhanden)
1. `scripts/gbt_dump.py`: zeigt die rohe Blockvorlage und ob der Pool sie versteht. **Ausgabe schicken**, falls etwas nicht passt.
2. Miner anschließen; Shares prüfen.

| Offen | Status |
|---|---|
| Bau der Node (Ubuntu 18.04, amd64 und arm64) | **im CI gebaut, grün** (Raspberry Pi 5 selbst: nicht geprüft) |
| Start der Node, Genesis-Hash Mainnet | **im CI geprüft, grün** |
| Adress-Kodierung (`N…`, `D…`) gegen `validateaddress` | **im CI gegen die echte Node geprüft, grün** |
| Vorlagenform, Transaktionsformat (nTime, Kommentarfeld), Blockannahme im **Testnet** | **im CI gemessen, grün** (3 Blöcke angenommen); im **Mainnet** ungemessen |
| Zeitregel (Blockzeit ≤ Coinbase-Zeit + 15 s) | im Testnet mit Coinbase-Zeit = Blockzeit bestätigt; Grenzfälle ungemessen |
| Mainnet-Sync bis zur Spitze, Dauer auf dem Pi 5, Speicherbedarf | ungemessen (CI: 12.500 Blöcke in ca. 40 s auf amd64, nur ein Anfang) |
| Peers im Mainnet über DNS-Seeds | im CI funktioniert (7 Verbindungen), Dauerzustand ungeprüft |
| Reife 80 Blöcke | aus dem Quellcode (`nCoinbaseMaturity`), ungeprüft |
| Version-Rolling, Blöcke mit Mempool-Transaktionen | ungeprüft |
| Start auf dem Pi 5, Docker-Compose-Betrieb, umbrelOS, 5tratumOS | ungetestet |
| Echter Blockfund im Mainnet | **nie** |
| Chance auf einen Blockfund | Schätzung ohne Messung: sehr gering für ein Gerät mit ca. 1 TH/s |
