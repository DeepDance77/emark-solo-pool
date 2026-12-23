"""Node-Status aus den RPCs der eMark-Node (v2.1.1.0, alter Bitcoin-0.8/PPCoin-Stil).

Diese Node kennt weder getblockchaininfo noch getnetworkinfo. Verwendet werden getinfo (Hoehe, Verbindungen, Difficulty,
Testnet-Flag, Version), getbestblockhash + getblock (Zeit der Spitze) und getmininginfo (Netzwerk-Hashrate in MH/s, Blockwert).
Es gibt keinen Header-Zaehler und kein Flag fuer den Initial Block Download: dessen Stand wird aus dem Alter der Spitze
geschaetzt (aelter als 24 Stunden = Synchronisation). Das ist eine Schaetzung der Anzeige; ob `getblocktemplate` bereit ist,
sagt allein die Node (Fehler -9 / -10, siehe template.py).

Wichtige Regel: Die Difficulty ist nur Anzeige, niemals Grundlage fuer die Blockpruefung. Das Target des
naechsten Blocks liefert allein getblocktemplate; bis dahin sind next_bits/next_target/next_reward_units None.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field
from typing import Any

from demcommon.rpc import RpcAuthError, RpcClient, RpcConnectionError, RpcError, RpcWarmup

STALE_TIP_SECONDS = 2 * 3600
GENESIS_TO_CHAIN = {
    "000000bc0ddf15573115c44b81d8b10e9ebd868b5c967f408bda273656f30e28": "main",
    "0000752b9e9142c3ec3d9e84f86feb59ce9e7e44d64996b5a021dbf55e3b4355": "test",
    "00139c39e6641a864a384ba4f6b351e98498e7e3ee7463433e8440ad307450f2": "regtest",
}


@dataclass
class NodeStatus:
    state: str = "offline"  # offline | auth_error | starting | syncing | no_peers | synced
    message: str = ""
    chain: str | None = None
    blocks: int | None = None
    headers: int | None = None
    ibd: bool | None = None
    sync_percent_estimate: float | None = None  # verificationprogress*100, nur Schaetzung
    sync_blocks_percent: float | None = None  # blocks/headers*100
    best_hash: str | None = None
    tip_time: int | None = None
    tip_age_seconds: int | None = None
    difficulty_tip: float | None = None  # Difficulty des letzten Blocks (nur Anzeige)
    network_hashps: float | None = None  # Schaetzung der Node, nicht garantiert zuverlaessig
    network_ghps: float | None = None
    peers: int | None = None
    peers_in: int | None = None
    peers_out: int | None = None
    subversion: str | None = None
    fullversion: str | None = None
    size_on_disk: int | None = None
    warnings: str = ""
    mining_ready: bool = False
    mining_ready_reason: str = ""
    next_bits: str | None = None  # aus getblocktemplate
    next_target: str | None = None
    next_reward_units: int | None = None  # coinbasevalue der Vorlage in Einheiten (Subvention plus Gebuehren)
    degraded: list[str] = field(default_factory=list)  # Abfragen, die fehlgeschlagen sind
    updated_at: int = 0

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _opt(rpc: RpcClient, status: NodeStatus, method: str, params: list | None = None) -> Any:
    """Optionale Abfrage: Fehler fuehren nicht zum Abbruch, nur zu 'degraded'."""
    try:
        return rpc.call(method, params)
    except (RpcError, RpcConnectionError, RpcAuthError):
        status.degraded.append(method)
        return None


def fetch_node_status(rpc: RpcClient, now: int | None = None, network: str = "main") -> NodeStatus:
    st = NodeStatus(updated_at=int(now if now is not None else time.time()))
    try:
        info = rpc.call("getinfo")
    except RpcWarmup as exc:
        st.state, st.message = "starting", exc.message
        return st
    except RpcAuthError:
        st.state, st.message = "auth_error", "RPC-Zugangsdaten abgelehnt"
        return st
    except (RpcConnectionError, RpcError) as exc:
        st.state, st.message = "offline", str(exc)
        return st

    st.blocks = info.get("blocks")
    st.peers = info.get("connections")
    st.fullversion = info.get("version")
    st.subversion = f"/eMark:{info.get('version')}/" if info.get("version") else None
    st.warnings = info.get("errors") or ""
    # `getinfo` meldet nur "testnet" (fuer Regtest ebenfalls false). Die Kette wird deshalb am Genesisblock erkannt
    # (src/chainparams.cpp); ohne Antwort entscheidet die eingestellte Kette.
    genesis = _opt(rpc, st, "getblockhash", [0])
    st.chain = GENESIS_TO_CHAIN.get(genesis) if isinstance(genesis, str) else None
    if st.chain is None:
        st.chain = "test" if info.get("testnet") else network
    diff = info.get("difficulty")
    if isinstance(diff, dict):
        diff = diff.get("proof-of-work")
    st.difficulty_tip = float(diff) if isinstance(diff, (int, float)) else None

    best = _opt(rpc, st, "getbestblockhash")
    if isinstance(best, str):
        st.best_hash = best
        blk = _opt(rpc, st, "getblock", [best])
        if isinstance(blk, dict) and isinstance(blk.get("time"), int):
            st.tip_time = blk["time"]
            st.tip_age_seconds = max(0, st.updated_at - st.tip_time)
    st.ibd = bool(isinstance(st.tip_age_seconds, int) and st.tip_age_seconds > 24 * 3600) if st.chain == "main" else False

    mining = _opt(rpc, st, "getmininginfo")
    if mining:
        mh = mining.get("netmhashps")
        if isinstance(mh, (int, float)):
            st.network_hashps = float(mh) * 1e6
            st.network_ghps = st.network_hashps / 1e9
        bv = mining.get("blockvalue")
        # `blockvalue` ist die Subvention des naechsten Blocks OHNE Gebuehren; Anzeigewert, nicht die Vorlage.

    behind = 0
    if st.ibd:
        st.state = "syncing"
    elif st.peers == 0:
        st.state = "no_peers"
    else:
        st.state = "synced"

    # getblocktemplate verlangt Peers und das Ende des Initial Block Downloads (rpcmining.cpp).
    if st.ibd:
        st.mining_ready, st.mining_ready_reason = False, "Node synchronisiert noch (Initial Block Download)"
    elif not st.peers:
        st.mining_ready, st.mining_ready_reason = False, "Keine Peers verbunden (die eMark-Node verlangt mindestens einen)"
    else:
        st.mining_ready, st.mining_ready_reason = True, "Voraussetzungen fuer getblocktemplate erfuellt"

    if isinstance(st.tip_age_seconds, int) and st.tip_age_seconds > STALE_TIP_SECONDS and st.state == "synced":
        st.message = "Letzter Block ist aelter als 2 Stunden"
    return st
