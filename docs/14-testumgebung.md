# Phase 14 – Testumgebung für die Blockfindung

Ziel (Auftrag, Abschnitt 14): reproduzierbare Tests der gesamten Blockkonstruktion, ein eigener Stratum-Testminer, Vergleich mit eMark-Core. **Der Mining-Teil darf erst „produktionsreif" heißen, wenn die Live-Prüfung unten gegen einen echten Core bestanden ist.** Dieses Dokument trennt streng, was hier gelaufen ist und was nicht.

## Testnet statt Regtest
Der Regtest der eMark-Node ist für Mining unbrauchbar: Er benutzt die Prüfpunkte des Mainnets (Höhen 0, 111, 171); die Node bleibt im Initial Block Download, solange die Höhe unter 171 liegt, und lehnt Blöcke bei Höhe 111 mit anderem Hash ab. Deshalb läuft die Live-Prüfung im **Testnet** (`-testnet`, Genesis-Bits `1f00ffff` ≈ 65.000 Hashes je Block, Reife 10). Die Node verlangt für `getblocktemplate` **immer** mindestens einen Peer und das Ende des Initial Block Download (rund 15 s nach dem letzten Blockwechsel), deshalb zwei verbundene Testnet-Nodes (die zweite mit `-listen=0`). **Im CI ausgeführt (grün, 2026-12-23).** `scripts/testnet_e2e.py` lässt den Pool Blöcke finden und prüft sie gegen die Node (`getblock <hash> true`: Hash, Höhe, Nonce, nBits, Merkle-Wurzel, Zeit, Hauptkette, Coinbase mit einer Ausgabe an die konfigurierte Adresse, Coinbase-Zeit = Blockzeit, Betrag = `coinbasevalue`).

## Der Testminer (`stratum/dempool/testminer.py`)
Ein echter Stratum-V1-Client (TCP), der **nichts aus dem Pool importiert**: Coinbase, Merkle-Wurzel, Header, SHA256d, Compact-Target und Share-Target sind eigener Code. Ein Treffer ist damit eine Gegenprobe der Pool-Logik, kein Selbsttest.
`python -m dempool.testminer --host H --port P --user ADRESSE.worker --scenario NAME` (Standard `all`, `--json` für Maschinenlesbares, `--scenario mine --blocks N` zum Minen).

| Szenario | Prüft | Erwartung |
|---|---|---|
| `block` | Hash ≤ Netzwerk-Target | angenommen, Block gebaut |
| `share` | Netzwerk-Target < Hash ≤ Share-Target | angenommen, **kein** Block |
| `low-difficulty` | Hash über Share- und Netzwerk-Target | Fehler 23 |
| `bad-nonce` | Nonce kein 8-stelliger Hex-Wert (4 Varianten) | abgelehnt |
| `tampered-merkle` | Miner rechnet mit verändertem Merkle-Zweig und „findet" damit einen Block | abgelehnt, nie eingereicht |
| `tampered-coinbase` | dasselbe mit veränderter Coinbase | abgelehnt, nie eingereicht |
| `stale` | Share für einen durch neuen Block ersetzten Job | abgelehnt |
| `duplicate` | derselbe Share zweimal | zweiter: Fehler 22 |
| `unknown-job`, `bad-extranonce2`, `unauthorized` | Protokollfehler | abgelehnt (21 / 20 / 24) |

Eine wichtige Eigenschaft, die der Test festschreibt: **Ein Hash unter dem Netzwerk-Target ist immer ein Block, auch wenn er die Pool-Difficulty verfehlt** (`test_block_is_built_even_if_pool_difficulty_is_missed`). Umgekehrt löst ein Hash zwischen Netzwerk- und Share-Target keinen Block aus.

## Automatisierte Tests (`tests/test_testminer.py`, `tests/test_testnet_script.py`)
Echter Pool (TCP, SQLite) gegen simulierten Core:
- **Weiches Netzwerk-Target** (Regtest-Genesis-Bits 2000ffff, jeder 256. Hash trifft): Block, Blockbau mit unabhängigem Decoder (80-Byte-Header identisch mit dem des Testminers, ohne SegWit und ohne Blocksignatur), jede Fehlerklasse, veralteter Job nach neuem Block, Node lehnt mit −100 ab (Status `rejected`, Code −100, nie „akzeptiert"), ungültige Vorlage (Target passt nicht zu nBits → keine Jobs).
- **Vorlage mit drei echten Transaktionen:** Merkle-Wurzel im Header == Wurzel, unabhängig aus den Transaktions-IDs berechnet; veränderter Zweig wird abgelehnt.
- **Hartes Netzwerk-Target (2^240):** Share-Target 16× weicher. Ein Share nur über dem Share-Target wird akzeptiert und erzeugt **keinen** Block; ein Share direkt über dem Netzwerk-Target ebenfalls nicht; ein Treffer ≤ Netzwerk-Target wird Block (Zähler der Diagnose stimmen).
- **Referenzdaten:** Der Rechenweg des Testminers ergibt die Genesis-Hashes aus dem Quellcode (Main, Test, Regtest; SHA256d über den 80-Byte-Header). Das bestätigt Header-Layout und Hash-Verfahren von eMark.
- **Testnet-Skript im Selbsttest** gegen die simulierte Node (zeigt nicht, dass die echte Node die Blöcke annimmt).

### Gegenprobe (Mutationstest)
Absichtlich eingebaute Fehler im Pool werden erkannt:
| Fehler im Pool | Erkannt durch |
|---|---|
| Block nur, wenn auch Share-Target erreicht | 4 Tests |
| Netzwerk-Target um Faktor 2 zu weich | 3 Tests |
| Merkle-Zweig ignoriert | 2 Tests (zuerst **nicht** erkannt, weil die einfache Vorlage keine Transaktionen hatte; deshalb die Transaktions-Szenarien) |

## Live-Prüfung gegen die echte Node (im CI ausgeführt)
`scripts/testnet_e2e.py` startet den Pool gegen eine **echte** Node im Testnet und prüft gegen deren Antworten:
1. Genesis ist die des Testnets (sonst Abbruch), Pool bekommt eine gültige Vorlage.
2. Fehlerfälle (veränderte Coinbase/Merkle-Wurzel, falsche Nonce, unbekannter Job …), danach **Blockhöhe unverändert**.
3. Testminer findet N Blöcke; je Block: Hash laut Node == selbst berechneter Hash, Höhe, Nonce, nBits, Merkle-Wurzel, Zeit, Hauptkette, **Coinbase-Ausgabe == Adresse**, Betrag, Coinbase-Zeit, Spitze der Kette, Blockhistorie des Pools.

```
eMarkd -testnet -server -rpcuser=u -rpcpassword=<mindestens 20 Zeichen> -rpcport=19001 -port=19002
python scripts/testnet_e2e.py --rpc-url http://127.0.0.1:19001/ --rpc-user u --rpc-password <passwort> --blocks 3
```
Erwartung: letzte Zeile `ERGEBNIS: ALLES IN ORDNUNG`. Jede Zeile `FEHLER` bitte vollständig melden, ebenso das `debug.log` der Node. Das Skript arbeitet mit einer frisch erzeugten Adresse ohne Schlüssel und verweigert alles außer Testnet.

## Grenzen
- Gegen die echte Node lief nur das Testnet im CI (siehe oben). Mainnet ist ungeprüft.
- Echte Miner (ASIC, Bitaxe) sprechen Stratum mit Eigenheiten (Version-Rolling, `suggest_difficulty`). Das prüft nur der Betrieb auf echter Hardware.
- Die Testminer-Szenarien `share` und `low-difficulty` brauchen ein Netzwerk-Target, das nicht „fast alles trifft“; der Test-Pool nutzt dafür ein eigenes, härteres Target.
