# Phase 8 – Blockbau, Einreichung und Statusverfolgung

Stand: Code geschrieben und getestet (287 Tests insgesamt, 38 neu in dieser Phase). Der Weg Miner → Stratum → Share-Prüfung → Blockbau → `submitblock` ist durchgehend getestet, **aber nur gegen einen simulierte Node**. Ein echter Block wurde nie eingereicht.

## Bestandteile (`stratum/dempool/`)
| Datei | Zweck |
|---|---|
| `block.py` | Kompletten Block aus dem Blockkandidaten bauen, mit unabhängiger Gegenprüfung |
| `submitter.py` | `BlockSubmitter`: Journal, Einreichung mit Wiederholung, Antwort-Auswertung, Status bis zur Reife, Wiederherstellung nach Neustart |

## Blockaufbau (eMark `CBlock`)
`Header (80 Byte) | Anzahl Transaktionen (Varint) | Coinbase | Vorlagen-Transaktionen | 0x00`
- Die letzte `0x00` ist die **leere Blocksignatur** (`vchBlockSig`). Bei PoW prüft der Core sie nicht (siehe `01-bestandsaufnahme.md`, Abschnitt 4).
- Die Coinbase steht mit Witness im Block, wenn die Vorlage ein Witness-Commitment hat.
- Die Transaktionen der Vorlage werden unverändert und in Vorlagenreihenfolge übernommen.
- **Gegenprüfung vor dem Senden** auf zweitem Weg: Merkle-Wurzel über den vollständigen Baum (statt über den Zweig), Vorgänger-Hash, Hash-Digest und erneut `Hash ≤ Netzwerk-Target`. Bei Abweichung wird **nicht** gesendet, sondern laut als Fehler protokolliert.

## `submitblock` bei eMark (aus dem Quellcode gelesen)
| Antwort | Bedeutung | Unsere Bewertung |
|---|---|---|
| `null` | Block angenommen | Erfolg, danach Kettenprüfung |
| `"duplicate"` | Node kennt den Block schon | Erfolg nur, wenn er in der besten Kette liegt |
| `"duplicate-invalid"` | bekannt, aber ungültig | abgelehnt |
| `"inconclusive"` | angenommen, aber nicht (sicher) in der besten Kette | wird beobachtet |
| anderer String | Ablehnungsgrund (z. B. `bad-cb-amount`) | abgelehnt, Grund gespeichert |
| **Antwort `"rejected"`** | Block abgelehnt, **ohne Grund** (der steht im `debug.log` der Node) | abgelehnt |
| RPC-Fehler −22 | Block nicht lesbar | abgelehnt, als **interner Fehler** markiert |
| Verbindungsfehler, Timeout | Node nicht erreichbar | bis zu 5 Wiederholungen, dann `submit_error` |

**Leere Ablehnung:** Die Node nennt den Grund nur im `debug.log`; der Einreicher meldet „rejected – reason is in the node's debug.log“ (es gibt keinen Proposal-Modus). `null` bedeutet nur „nicht sofort abgelehnt“: ein verwaister Block liefert ebenfalls `null`, deshalb zählt erst `getblock` (`confirmations`).

## Status (Auftragsabschnitt 11)
`candidate` (möglicher Fund) → `submitted` (zur Node übermittelt) → `node_accepted` (angenommen **und** in der besten Kette) → `network_confirmed` (Tiefe ≥ 6) → `mature` (Belohnung reif).
Daneben `rejected`, `inconclusive`, `submit_error`, `orphaned`.

**Auszahlung:** `payout_status` ist `none` bis zur Annahme durch die Node, danach `immature`, bei Reife `mature`. Vor `node_accepted` steht nie etwas anderes (eigener Test prüft den Zustand **während** `submitblock` läuft).

## Reife
Die Coinbase-Reife beträgt **80 Blöcke** (Testnet 10), laut Quellcode. Das Dashboard zeigt „Noch N Blöcke (k von 81 Bestätigungen)". **Ungeprüft** gegen eine echte eMark-Core.

## Sicherheitsnetze
- **Journal:** Jeder Kandidat wird **vor** dem Senden samt Block-Hex in `blocks.jsonl` gesichert (`fsync`), jede Statusänderung ebenfalls. Fällt die Node aus oder stürzt der Prozess ab, ist der Block nicht verloren.
- **Wiederherstellung:** `recover()` liest das Journal. Nicht abgeschlossene Einreichungen werden beim nächsten Poll erneut gesendet, **solange der Vorgänger noch der Tip ist**; andernfalls gilt der Block als `orphaned`.
- **Kein Warten im Share-Pfad:** Die Einreichung läuft als Hintergrundaufgabe, die Antwort an den Miner wird nicht aufgehalten.
- Fehler in Callbacks stören die Einreichung nie.

## Laufende Beobachtung
`poll_status()` fragt je aktivem Block `getblock <hash>` ab: `confirmations ≥ 1` = in der besten Kette, `−1` = nicht in der besten Kette, Fehler −5 = unbekannt. Ein vorher angenommener Block, der verschwindet oder `−1` meldet, wird `orphaned`. Die Funktion muss **periodisch aufgerufen** werden (empfohlen alle 30 s, Verdrahtung in Phase 11/15).

## Grenzen
- **Nicht gegen eine echte Node geprüft.** Verhalten von `submitblock` und `getblock` stammt aus dem Quellcode, nicht aus einem Lauf.
- Der entscheidende Beweis ist ein Block, den die echte Node im Testnet annimmt (`LIVE-CHECKS.md`).
- Ob ein per Version-Rolling gefundener Block akzeptiert wird, zeigt erst ein echter Fund oder ein Testnet-Lauf mit gerollter Version.
- „Im Netzwerk bestätigt" bedeutet: in der besten Kette **unserer** Node mit Tiefe ≥ 6. Eine Gegenstelle mit anderer Kette kann nur über eine spätere Umorganisation sichtbar werden (dann `orphaned`).
- Eine laufende Anwendung (Hauptprogramm, das alles verdrahtet) entsteht erst in Phase 11/15.
