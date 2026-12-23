# Changelog

## 0.1.0 (geplant, noch nicht veröffentlicht)
Erste Version für Deutsche eMark (DEM), abgeleitet aus der Cheetahcoin-Variante der Solo-Pool-Familie.
- Pool angepasst an eMark v2.1.1.0: Transaktionsformat mit `nTime` und Kommentarfeld, Block mit leerer Blocksignatur, Blockversion ≥ 7, Coinbase-Zeit = Job-Zeit, kein ntime-Rolling.
- Blockvorlage über `getblocktemplate` ohne Parameter (kein `rules`, kein Long-Poll); Auffrischung regelmäßig plus Watchdog auf `getbestblockhash`.
- Node-Status über `getinfo`/`getmininginfo`/`getblock`; Kette wird am Genesis-Hash erkannt.
- 6 Dezimalstellen, Adressen `N…`/`D…`, Reife 80 Blöcke.
- Node-Image aus dem Quellcode (Tag v2.1.1.0, fester Commit), Ubuntu 18.04; RPC-Zugang über `rpcuser`/`rpcpassword` in `eMark.conf`.
- Testnet-Ende-zu-Ende-Prüfung (`scripts/testnet_e2e.py`, Workflow „Testnet gegen echte Node“) statt Regtest.
- Dashboard: eigenes Logo (Ein-Mark-Münze), Deutsch/Englisch, Projekt-Tab, Spendenzeile.
- Im CI gemessen: Node baut auf amd64/arm64, Adress-Prüfung stimmt, im Testnet nimmt die echte Node 3 Pool-Blöcke an.
- Nicht produktionsreif freigegeben; siehe README.
