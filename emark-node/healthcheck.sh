#!/bin/sh
# Healthy, wenn der RPC-Server antwortet. Warmup (Fehler -28) zaehlt als gesund.
# eMarkd ist zugleich der RPC-Client (es gibt keine eigene CLI); die Zugangsdaten stehen in eMark.conf (rpcuser/rpcpassword),
# damit kein Passwort auf der Kommandozeile steht.
set -u
DATA_DIR="${DATA_DIR:-/data}"
case "${DEM_NETWORK:-main}" in test) net="-testnet" ;; *) net="" ;; esac
out="$("${DEM_BIN:-eMarkd}" "-datadir=$DATA_DIR" "-conf=$DATA_DIR/eMark.conf" -rpcconnect=127.0.0.1 -rpcport=4444 $net getblockcount 2>&1)"
rc=$?
[ "$rc" -eq 0 ] && exit 0
case "$out" in *"-28"*|*"Loading"*|*"Verifying"*|*"Rescanning"*) exit 0 ;; esac
exit 1
