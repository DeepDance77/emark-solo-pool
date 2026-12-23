# Node-Container (eMark)

Stand: Der Container **baut und startet im CI auf amd64 und arm64** (GitHub-Runner, siehe [`LIVE-CHECKS.md`](LIVE-CHECKS.md)); auf dem Raspberry Pi 5 selbst wurde er noch nicht betrieben. Die Angaben zum Verhalten stammen aus dem Quellcode von eMark v2.1.1.0 (emarkproject/eMark, MIT).

| Datei | Zweck |
|---|---|
| `emark-node/Dockerfile` | Baut `eMarkd` per `make -f makefile.unix` aus dem Quellcode (Ubuntu 18.04, OpenSSL 1.0, Berkeley DB 5.3, Boost 1.65), **mit** Wallet, ohne UPnP. Kein Eingriff in den Quellcode. Holt genau den Commit aus `versions.env` und bricht ab, wenn er nicht stimmt |
| `emark-node/versions.env` | Repository, Tag `v2.1.1.0`, fester Commit `40b9f0ad…df`, Genesis-Hashes (Main und Test) |
| `emark-node/entrypoint.sh` | Erzeugt RPC-Zugangsdaten, schreibt `eMark.conf` (`rpcuser`/`rpcpassword`, `staking=0`), startet `eMarkd` |
| `emark-node/healthcheck.sh` | Gesund, wenn der RPC antwortet; Warmup gilt als gesund |

## Besonderheiten dieser Node
- Es gibt **keine eigene CLI**: `eMarkd` ist zugleich der RPC-Client (`eMarkd -datadir=/data -conf=/data/eMark.conf getinfo`).
- Kein `rpcauth` und kein Cookie: Benutzer und Passwort stehen in `eMark.conf` (Modus 0600, im Datenordner der Node). Dasselbe Passwort liegt in `/secrets/node-rpc.env` für den Pool.
- Es gibt kein `-rpcbind`: mit `-rpcallowip` lauscht die Node auf allen Adressen im Container. Der Port 4444 wird nie veröffentlicht.
- Kein Prune, kein Long-Poll. `getblocktemplate` braucht die **Wallet** (Mining-Schlüssel) und Peers; die Wallet bleibt leer, der Pool nutzt nichts daraus. Sende nie Geld an die Wallet der Node.
- Staking ist abgeschaltet (`staking=0`); der Pool erzeugt nur PoW-Blöcke.
- Der Regtest ist für Mining unbrauchbar; `DEM_NETWORK` kennt deshalb nur `main` und `test`.

## Warum aus dem Quellcode?
Für eMark kennen wir keine fertigen Linux-arm64-Binaries mit prüfbaren Prüfsummen. Wir erfinden keine Prüfsummen. Der Quellcode wird deshalb auf einem nativen amd64- und einem nativen arm64-Runner gebaut. Der Code ist alt und braucht ältere Bibliotheken (Ubuntu 18.04 ist nicht mehr gepflegt; das ist ein bekannter Schwachpunkt für spätere Updates).

## Sicherheit
- Zufälliges RPC-Passwort, nur in `/secrets/node-rpc.env` und `eMark.conf` (beide 0600), nie in Logs oder auf der Kommandozeile.
- RPC-Port 4444 wird nie veröffentlicht. Veröffentlicht wird nur P2P 4555.
- Der Quellcode wurde **nicht** auf Schadcode geprüft. Es gibt keine Release-Signatur, die wir geprüft hätten.

## Peers
Die Node hat DNS-Seeds und eingebaute Adressen (laut `chainparams.cpp`). Ob sie heute funktionieren, ist ungeprüft. Wir kennen keine verifizierten festen Peers und tragen deshalb keine ein; mit `ADDNODES="ip,ip"` (nur IPv4) lassen sich welche setzen. Der Anschub-Prozess (`PEER_KICK`, Standard an) versucht sie per `addnode … onetry`, solange keine Verbindung besteht.

## Einstellungen
`DEM_NETWORK` (main/test), `DBCACHE_MB` (Standard 100), `MAX_CONNECTIONS`, `RPC_ALLOW_IP`, `ADDNODES`, `PEER_KICK`. Die Dashboard-Einstellung „Prune“ hat bei dieser Node keine Wirkung.

## Hinweis zur Quelle
Der Tag `v2.1.1.0` ist ein annotierter Tag; geprüft wird der Commit, auf den er zeigt (`40b9f0ad…`). Der Quellcode für diese Doku wurde am Stand `master` (86ce527) gelesen. Gegenüber dem Tag unterscheiden sich laut `git diff` nur Qt-Oberfläche, Versionsnummer und der Alert-Schlüssel (`chainparams.h`); `main.cpp`, `rpc*.cpp`, `pow`-Code und `chainparams.cpp` sind identisch.

## arm64
Das mitgelieferte, alte LevelDB kennt aarch64 nicht („Please implement AtomicPointer for this platform“, im ersten CI-Lauf gemessen; amd64 baute fehlerfrei). Für arm64 setzt das Dockerfile Compiler-Optionen, die dem LevelDB eine Speicherschranke (`__sync_synchronize`) geben, ohne den Quellcode zu ändern. Der Bau gelang damit im CI und der Daemon startete; ob er auf dem Pi 5 dauerhaft korrekt läuft, ist ungeprüft.

## RPC-Zugriff (`-rpcallowip`)
Die alte Node kennt bei `-rpcallowip` keine CIDR-Schreibweise, nur Platzhalter (`192.168.*`). Mit CIDR lehnt sie jeden Zugriff aus dem Docker-Netz mit HTTP 403 ab; der Pool zeigte das als „Zugangsdaten abgelehnt“ (auf dem Pi gemeldet, Ursache im Quellcode `rpcserver.cpp` gefunden). Der Entrypoint wandelt `/8`, `/16`, `/24` und `172.16.0.0/12` in Platzhalter um. Im CI wurde dieser Weg nicht geprüft, weil dort nur über Loopback verbunden wurde.
