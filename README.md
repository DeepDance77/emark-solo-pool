# DeepDance Deutsche eMark Solo Node

Eigene Deutsche-eMark-(DEM)-Full-Node mit Stratum-V1-Solo-Mining-Pool für Raspberry Pi 5 (ARM64), 5tratumOS und Umbrel.

## Funktionsübersicht
- eMark v2.1.1.0 (MIT, aus dem Quellcode gebaut) als eigener Container (RPC bleibt intern), eigener Stratum-V1-Solo-Pool (SHA256d), ein Pool-Prozess mit Dashboard.
- Blockfindung zuerst: jeder Hash ≤ Netzwerk-Target wird gebaut, gegengeprüft, mit Journal eingereicht und bis zur Reife verfolgt; Datenbank und Oberfläche sind davon unabhängig.
- VarDiff je Miner, Miner-Verwaltung, Hashrate-Fenster, Blockhistorie, Diagnose-Export je Block, Backup/Restore.
- Dashboard (React, Deutsch/Englisch): Übersicht, Miner, Blöcke, Diagnose, Verbindung, Einstellungen, Projekt.
- Keine privaten Schlüssel im Pool: Auszahlung per Coinbase direkt an **deine** Adresse.

## Status: neu, in Entwicklung (0.1.0), nicht produktionsreif freigegeben
Der Pool entstand aus der Cheetahcoin-Variante der Solo-Pool-Familie und wurde nach dem Quellcode von eMark v2.1.1.0 (Kette „DEM Volume Two“) umgebaut. eMark ist ein altes Peercoin/NovaCoin-artiges Protokoll mit eigenen Regeln (siehe unten); der Pool musste deshalb an Transaktionsformat, Blockvorlage, RPC-Befehlen und Zeitregeln angepasst werden.

**Im CI (GitHub Actions) gemessen:** Die Node baut und startet auf amd64 und arm64, verbindet sich im Mainnet mit Peers und beginnt zu synchronisieren, der Genesis-Hash stimmt, die Adress-Prüfung des Pools stimmt mit `validateaddress` der echten Node überein, und im **Testnet** fand der Pool drei Blöcke, die die echte Node annahm (Einzelheiten und Einschränkungen: [`docs/LIVE-CHECKS.md`](docs/LIVE-CHECKS.md)). **Nie gelaufen:** vollständiger Mainnet-Sync, Mainnet-Blockvorlage mit echter Difficulty, Raspberry Pi 5, Docker-Compose-/Umbrel-Betrieb, 5tratumOS, echte Miner, ein echter Blockfund im Mainnet. Die Mining-Funktion ist **nicht als produktionsreif freigegeben**. Der Node-Quellcode wurde nicht auf Schadcode geprüft.

**Ehrliche Einordnung:** DEM ist ein kleiner Coin mit sehr geringer Chance auf einen Blockfund für kleine Miner (Größenordnung: wenige TH/s im Netzwerk-Vergleich zu rund 1 TH/s eines Bitaxe, eine Schätzung ohne Messung). Der Reiz liegt im Ausprobieren, nicht in einem sicheren Gewinn.

**Besonderheiten der eMark-Kette (aus dem Quellcode gelesen):**
- Hybrid aus Proof of Work und Proof of Stake. Der Pool erzeugt nur PoW-Blöcke (SHA256d, 80-Byte-Header, Blockversion 7).
- Jede Transaktion trägt eine Zeit (`nTime`) und ein Kommentarfeld. Die Blockzeit darf nur 15 s nach der Coinbase-Zeit liegen, deshalb ändert der Pool `ntime` nie (kein ntime-Rolling).
- 6 Dezimalstellen (1 DEM = 1.000.000 Einheiten). Subvention 25 DEM, halbiert alle 500.000 Blöcke, plus Gebühren. Reife 80 Blöcke.
- Block 1 und 2 der Kette enthalten laut Quellcode feste Beträge (130.149.312 und 20.000.000 DEM) für die Neuausgabe der Kette; das sind Altlasten des Projekts, nicht Teil dieses Pools.
- Die Node braucht für Blockvorlagen eine Wallet. Die Wallet bleibt leer und ungenutzt; sende nie Geld dorthin.
- Der Regtest der Node ist für Mining unbrauchbar (fest eingebaute Prüfpunkte); der Test läuft im Testnet.
- Kein Long-Poll, kein Prune, kein `getblockchaininfo`: Der Pool nutzt `getinfo`, `getmininginfo`, `getblock`, `getbestblockhash`.

Läuft neben den anderen Solo Pools (Peercoin, eCash, DigiByte, Bitcoin Cash, BCH2, Bitcoin, Bitcoin Silver, Fractal Bitcoin, Cheetahcoin) auf demselben Pi: eigene Ports (Dashboard 8793, Stratum 9885, P2P 4555 auf dem Host).

## Systemvoraussetzungen
Raspberry Pi 5 (4 GB, besser 8 GB) mit SSD, oder ein AMD64-/ARM64-Linux-Rechner; Docker mit Compose; Speicher für die Blockchain (Größe ungemessen, plane großzügig); Internet für die Node.

## Installation
- **Raspberry Pi 5 / Debian / Ubuntu:** [`docs/16-raspberry-pi.md`](docs/16-raspberry-pi.md). Kurzfassung: `cp .env.example .env`, `docker compose up -d`, Dashboard `http://<IP>:8793` (kein Passwort, nur im Heimnetz betreiben).
- **Umbrel:** eigener App-Store, siehe [`docs/18-umbrel.md`](docs/18-umbrel.md).
- **5tratumOS:** [`docs/17-5tratumos.md`](docs/17-5tratumos.md) (Einbindung fremder Stores ungeklärt).

## Auszahladresse
Der Pool hält keine Schlüssel. Erzeuge eine Adresse in **deiner eigenen** eMark-Wallet, trage sie im Dashboard unter *Einstellungen → Auszahlung* ein und bestätige. Mainnet-Adressen beginnen mit `N` (Skript-Adressen mit `D`); es gibt keine SegWit-Adressen. Die Belohnung (25 DEM plus Gebühren, laut Quellcode) wird direkt an sie ausgezahlt, reif nach 80 Blöcken. Details: [`docs/06-coinbase.md`](docs/06-coinbase.md).

## Miner einrichten
URL `stratum+tcp://<IP-des-Pools>:9885`, Benutzer `<Adresse>.<Workername>` (oder nur der Workername, wenn die Adresse eingestellt ist), Passwort `x`. Die Seite *Verbindung* im Dashboard zeigt kopierfertige Angaben.

## Difficulty
Share-Difficulty ist je Miner fest oder automatisch (VarDiff). Sie hat mit dem Netzwerk-Target nichts zu tun: **Jeder** Share wird zusätzlich gegen das echte Ziel geprüft. Siehe [`docs/09-vardiff.md`](docs/09-vardiff.md).

## Blockfindung und Diagnose
Ablauf und Statuswerte: [`docs/08-blockeinreichung.md`](docs/08-blockeinreichung.md). Je Block gibt es einen Diagnose-Export: [`docs/13-diagnostik.md`](docs/13-diagnostik.md). Testminer und Testnet: [`docs/14-testumgebung.md`](docs/14-testumgebung.md).

## Backup, Restore, Updates
Dashboard → *Einstellungen → Backup* ([`docs/11-backend.md`](docs/11-backend.md)). Die Blockchain muss nicht gesichert werden. Updates: neue Images, dann `docker compose up -d`; Daten liegen in Volumes.

## Fehlerbehebung
| Symptom | Prüfen |
|---|---|
| Keine Jobs / Miner bekommt nichts | Dashboard → Übersicht → Node: synchron, Peers vorhanden? Auszahladresse gesetzt? (Die Node liefert ohne Peers keine Vorlage.) |
| Miner „unauthorized" | Benutzername `<Adresse>.<Worker>`; Adresse beginnt mit `N` |
| Block „abgelehnt" | Die Node nennt keinen Grund; Diagnose-Export des Blocks öffnen und `debug.log` der Node prüfen |
| Pi: Container startet neu | `sh scripts/pi_check.sh` ausführen |

## Tests ausführen
Python 3.11+, keine Zusatzpakete:
```
PYTHONPATH=common:backend:tests:stratum python3 -m unittest discover -s tests
```
Frontend: `cd frontend && npm install && npm test`.

## Dokumentation
Alle Dokumente liegen in [`docs/`](docs/): Architektur, Node, RPC, Stratum, Coinbase, Shares, Blockeinreichung, VarDiff, Miner, Backend, Dashboard, Diagnose, Testumgebung, Docker, Raspberry Pi, 5tratumOS, Umbrel, Lizenzen und [`docs/LIVE-CHECKS.md`](docs/LIVE-CHECKS.md) (Prüfungen, die nur mit echter Hardware/Mainnet möglich sind).

## Lizenz
[PolyForm Strict License 1.0.0](LICENSE): Nutzung für nichtkommerzielle Zwecke ist erlaubt. Verändern, Weiterbauen, Weitergeben und kommerzielle Nutzung sind ohne Erlaubnis des Urhebers nicht erlaubt. Name und Logo „DeepDance“ gehören dem Projekt. Fremde Bestandteile (eMark, MIT; Bibliotheken) behalten ihre eigenen Lizenzen, siehe [`docs/19-lizenzen-abhaengigkeiten.md`](docs/19-lizenzen-abhaengigkeiten.md). Enthält keinen Code aus 5tratumOS, AxeSuite oder ckpool. Das Logo (eine Ein-Mark-Münze mit Schwarz-Rot-Gold-Rand) ist eine eigene Zeichnung, keine Kopie einer echten Münze oder eines Coin-Logos.
