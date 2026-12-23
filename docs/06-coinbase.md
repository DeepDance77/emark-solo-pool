# Coinbase und Auszahladresse (eMark)

## Auszahladresse
Base58Check-Adresse: Mainnet beginnt mit `N` (P2PKH, Versionsbyte 53) oder `D` (P2SH, Versionsbyte 30). Testnet: Versionsbyte 111 (P2PKH) und 196 (P2SH). Es gibt in eMark weder Bech32 noch CashAddr. Adressen anderer Coins und Adressen eines anderen Netzes werden abgelehnt. Die Prüfsumme wird geprüft; die Versionsbytes stammen aus dem Quellcode (`src/base58.h`/`chainparams.cpp`). Die Node-Gegenprobe (`validateaddress` muss die normalisierte Adresse liefern, `scripts/node_address_check.py`) ist **ungeprüft** und läuft erst, wenn die Node gebaut ist. Die Node nennt bei `validateaddress` kein Script; der Pool vergleicht deshalb die Adresse.

Im Miner trägst du als Benutzername `<Adresse>.<Workername>` ein.

## Coinbase-Aufbau
Transaktionsversion 1, **Transaktionszeit (`nTime`) = Job-Zeit**, ein Input (Höhe als Push, Pool-Tag `/dem-solo/`, Extranonce; 2 bis 100 Byte), genau ein Output: **dein Anteil = der ganze `coinbasevalue`** (Subvention 25 DEM, halbiert alle 500.000 Blöcke, plus Gebühren), Sperrzeit 0, leeres Kommentarfeld.

## Keine Pflicht-Outputs
eMark schreibt keine Ausgaben in der Coinbase vor. Das Dashboard zeigt „Dein Anteil bei einem Blockfund“ gleich der gesamten Belohnung. Nennt eine Vorlage doch ein `coinbasetxn`, baut der Pool **keinen** Block, statt einen ungültigen zu bauen.

## Reife
Die Belohnung ist nach 80 Bestätigungen verwendbar (`nCoinbaseMaturity` im Quellcode; Testnet 10). Das Dashboard zeigt „Noch N Blöcke (k von 81 Bestätigungen)“ (80 plus der Block selbst).

## Nicht gemessen
Alles in diesem Dokument stammt aus dem Quellcode v2.1.1.0 und der Pool-Logik, nicht aus Messungen an einer echten Node. Offen (siehe `LIVE-CHECKS.md`): Annahme der Coinbase mit Zeit und leerem Kommentar, Reife 80 Blöcke, Annahme eines echten Blocks.
