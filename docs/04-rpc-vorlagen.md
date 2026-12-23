# RPC und Blockvorlagen (eMark)

- Verwendete RPC-Befehle: `getblocktemplate` (ohne Parameter), `submitblock`, `getbestblockhash`, `getblock <hash>`, `getinfo`, `getmininginfo`, `getblockhash 0`, `validateaddress`. Die Node kennt **kein** `getblockchaininfo`, `getnetworkinfo`, `getblockheader` und keinen Proposal-Modus.
- `getblocktemplate` verlangt Peers (Fehler −9) und das Ende des Initial Block Download (−10) und braucht die Wallet der Node. Die Antwort enthält `version` (7), `previousblockhash`, `transactions` (`data`, `hash`, optional `fee`), `coinbaseaux`, `coinbasevalue`, `target`, `mintime`, `curtime`, `bits`, `height`. Es gibt kein `longpollid`, kein `rules`, kein `txid`, kein SegWit. Der Pool lehnt Vorlagen ab, die `default_witness_commitment`, `rules`, `coinbasetxn` oder Blockversionen unter 7 enthalten, und Transaktionen mit einer Zeit nach `curtime`.
- `coinbasevalue` = Subvention + Gebühren. Es gibt keine Pflichtausgaben: der gesamte Wert geht an die Auszahladresse.
- **Zeit:** Jede Transaktion trägt `nTime`. Die Coinbase bekommt die Job-Zeit (`max(mintime, curtime)`); die Blockzeit darf höchstens 15 s später liegen. Deshalb ändert der Pool `ntime` nie.
- `submitblock` antwortet `null` bei Annahme und `"rejected"` ohne Grund (der Grund steht im `debug.log` der Node). Auch ein verwaister Block liefert `null`; deshalb bestätigt der Pool die Annahme erst über `getblock` (`confirmations`, −1 = nicht in der Hauptkette).
- Beträge sind ganze Einheiten (1 DEM = 1.000.000, 6 Dezimalstellen).
- Block: 80-Byte-Header, Anzahl Transaktionen, Coinbase, Transaktionen, leere Blocksignatur (ein Byte `00`), keine Witness-Daten.
- Das Netz (Main/Test) erkennt der Pool am Genesis-Hash (`getblockhash 0`), weil `getinfo.testnet` im Regtest falsch ist.
- **Ungeprüft gegen eine echte Node:** Feldnamen und Form der Vorlage. Erster Test: `scripts/gbt_dump.py` (siehe `LIVE-CHECKS.md`).
