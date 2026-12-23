#!/bin/sh
# Startet eMarkd. Erzeugt beim ersten Start zufaellige RPC-Zugangsdaten (Passwort in $SECRETS_DIR/node-rpc.env und eMark.conf, Modus 0600).
# DEM_DRYRUN=1: schreibt Dateien, gibt die Startargumente aus und beendet sich (fuer Tests).
set -eu
umask 077

die() { echo "entrypoint: $*" >&2; exit 1; }

NETWORK="${DEM_NETWORK:-main}"
DATA_DIR="${DATA_DIR:-/data}"
SECRETS_DIR="${SECRETS_DIR:-/secrets}"
DEM_BIN="${DEM_BIN:-eMarkd}"
RPC_PORT=4444
RPC_USER=dempool
# Komma-getrennte Netze, die den RPC erreichen duerfen (private Docker-Netze). Der RPC-Port wird nie veroeffentlicht.
RPC_ALLOW_IP="${RPC_ALLOW_IP:-172.16.0.0/12,192.168.0.0/16,10.0.0.0/8}"
DBCACHE_MB="${DBCACHE_MB:-100}"
MAX_CONNECTIONS="${MAX_CONNECTIONS:-40}"
# Optionale feste Start-Peers. Der Quellcode hat DNS-Seeds und eingebaute Adressen; wir kennen keine verifizierten aktuellen Peers und
# tragen deshalb keine ein. Setzen: ADDNODES="ip,ip" (nur IPv4, ohne Port), leer = keine.
ADDNODES="${ADDNODES-}"

# Vom Dashboard (Einstellungen) geaenderte Werte: <secrets>/node-tuning.env ueberschreibt die Werte aus dem Compose. Es werden nur
# die drei bekannten Schluessel gelesen, und nur reine Zahlen (sonst gilt der Wert aus dem Compose).
TUNING="${SECRETS_DIR:-/secrets}/node-tuning.env"
if [ -f "$TUNING" ]; then
  while IFS='=' read -r k v; do
    case "$k" in
      DBCACHE_MB|MAX_CONNECTIONS)
        case "$v" in ''|*[!0-9]*) echo "node-tuning.env: ignoriere $k (keine Zahl)" ;; *) eval "$k=\$v" ;; esac ;;
    esac
  done < "$TUNING"
fi

case "$NETWORK" in
  main) NETFLAG="" ;;
  test) NETFLAG="-testnet" ;;      # Der Regtest der Node ist fuer das Mining unbrauchbar (Mainnet-Pruefpunkte), deshalb nur main/test
  *) die "DEM_NETWORK must be main or test (got: $NETWORK)" ;;
esac
for v in DBCACHE_MB MAX_CONNECTIONS; do
  eval "val=\$$v"
  case "$val" in ''|*[!0-9]*) die "$v must be a non-negative integer" ;; esac
done
case "$RPC_ALLOW_IP" in ''|*[!0-9a-fA-F.:/,*]*) die "RPC_ALLOW_IP contains invalid characters" ;; esac
case "$ADDNODES" in *[!0-9.,]*) die "ADDNODES may contain only IPv4 addresses separated by commas" ;; esac

mkdir -p "$DATA_DIR" "$SECRETS_DIR"
CREDS="$SECRETS_DIR/node-rpc.env"
CONF="$DATA_DIR/eMark.conf"

RPC_PASSWORD=""
if [ -f "$CREDS" ]; then
  RPC_PASSWORD="$(sed -n 's/^RPC_PASSWORD=//p' "$CREDS" | head -n 1)"
fi
if [ -z "$RPC_PASSWORD" ]; then
  RPC_PASSWORD="$(openssl rand -hex 32)"
  [ -n "$RPC_PASSWORD" ] || die "could not generate RPC password"
fi
tmp="$CREDS.tmp.$$"
printf 'RPC_USER=%s\nRPC_PASSWORD=%s\nRPC_PORT=%s\n' "$RPC_USER" "$RPC_PASSWORD" "$RPC_PORT" > "$tmp"
chmod 600 "$tmp"
mv "$tmp" "$CREDS"

# Die alte eMark-Node kennt weder rpcauth noch Cookie-Anmeldung: Benutzer und Passwort stehen in eMark.conf (Modus 0600, nur im
# Datenordner der Node). Dasselbe Passwort liegt in $SECRETS_DIR/node-rpc.env fuer den Pool.
tmpc="$CONF.tmp.$$"
{
  echo "server=1"
  echo "listen=1"
  echo "printtoconsole=1"
  # Die Node braucht eine Wallet (getblocktemplate verlangt den Mining-Schluessel), die Wallet bleibt leer und ungenutzt.
  # Staking ist aus: kein Schluessel, keine Coins, kein Bedarf.
  echo "staking=0"
  echo "rpcuser=$RPC_USER"
  echo "rpcpassword=$RPC_PASSWORD"
  OLD_IFS="$IFS"; IFS=","
  for ip in $ADDNODES; do
    [ -n "$ip" ] && echo "addnode=$ip:4555"
  done
  IFS="$OLD_IFS"
} > "$tmpc"
chmod 600 "$tmpc"
mv "$tmpc" "$CONF"

# Die Node hat kein -rpcbind: mit -rpcallowip lauscht sie auf allen Adressen des Containers (der Port wird nie veroeffentlicht).
# -rpcthreads: mehr Luft fuer kurze Lastspitzen (Standard 4). Es gibt keinen Long-Poll (der Pool fragt regelmaessig).
set -- "-conf=$CONF" "-datadir=$DATA_DIR" "-rpcport=$RPC_PORT" \
  "-dbcache=$DBCACHE_MB" "-maxconnections=$MAX_CONNECTIONS" "-rpcthreads=8"
# Die alte Node versteht bei -rpcallowip KEINE CIDR-Schreibweise, nur Platzhalter (z. B. 192.168.*): mit CIDR lehnt sie jeden
# Docker-Zugriff mit HTTP 403 ab (am Raspberry Pi gemessen: "Zugangsdaten abgelehnt"). Deshalb werden /8, /16, /24 und 172.16.0.0/12
# hier in Platzhalter umgewandelt; Platzhalter-Eintraege werden unveraendert uebernommen.
allow() { set -- "$@"; ALLOW_ARGS="$ALLOW_ARGS -rpcallowip=$1"; }
ALLOW_ARGS=""
OLD_IFS="$IFS"; IFS=","
for net in $RPC_ALLOW_IP; do
  [ -n "$net" ] || continue
  case "$net" in
    */*)
      ip="${net%/*}"; bits="${net#*/}"
      a="${ip%%.*}"; rest="${ip#*.}"; b="${rest%%.*}"; rest="${rest#*.}"; c="${rest%%.*}"
      case "$bits" in
        8) allow "$a.*" ;;
        16) allow "$a.$b.*" ;;
        24) allow "$a.$b.$c.*" ;;
        12) [ "$a" = "172" ] && [ "$b" = "16" ] || die "RPC_ALLOW_IP: /12 wird nur fuer 172.16.0.0/12 unterstuetzt"
            i=16; while [ "$i" -le 31 ]; do allow "172.$i.*"; i=$((i + 1)); done ;;
        *) die "RPC_ALLOW_IP: nur /8, /12 (172.16.0.0), /16 und /24 werden unterstuetzt, oder Platzhalter wie 192.168.*" ;;
      esac ;;
    *) allow "$net" ;;
  esac
done
IFS="$OLD_IFS"
for arg in $ALLOW_ARGS; do set -- "$@" "$arg"; done
[ -n "$NETFLAG" ] && set -- "$@" "$NETFLAG"

if [ "${DEM_DRYRUN:-0}" = "1" ]; then
  echo "DRYRUN: $DEM_BIN $*"
  exit 0
fi

# Anschubhilfe fuer die Peer-Suche (bei anderen Pools am echten Raspberry Pi gemessen: die Node blieb nach dem Start bei 0 Verbindungen).
# Dieser Hintergrundprozess versucht per `addnode ... onetry` die Adressen aus ADDNODES, solange keine Verbindung besteht, und beendet
# sich, sobald Verbindungen da sind. Schreibt nichts in die Konfiguration. Bei eMark NOCH NICHT gemessen.
if [ "${PEER_KICK:-1}" = "1" ] && [ -n "$ADDNODES" ]; then
  (
    cli() { "$DEM_BIN" "-datadir=$DATA_DIR" "-conf=$CONF" "-rpcport=$RPC_PORT" $NETFLAG "$@" 2>/dev/null; }
    sleep 90
    tries=0
    while [ "$tries" -lt 60 ]; do
      n="$(cli getconnectioncount || echo err)"
      case "$n" in
        ''|*[!0-9]*) ;;                                   # RPC noch nicht bereit
        0)
          echo "peer-kick: keine Verbindungen, versuche die Adressen aus ADDNODES"
          OLD_IFS="$IFS"; IFS=","
          for ip in $ADDNODES; do
            [ -n "$ip" ] && cli addnode "$ip:4555" onetry >/dev/null
          done
          IFS="$OLD_IFS" ;;
        *) echo "peer-kick: $n Verbindungen, fertig"; exit 0 ;;
      esac
      tries=$((tries + 1))
      sleep 60
    done
  ) &
fi
exec "$DEM_BIN" "$@"
