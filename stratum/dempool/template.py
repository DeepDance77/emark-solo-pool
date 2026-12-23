"""getblocktemplate lesen, pruefen und typisieren.

Verhalten der eMark-Node nach dem Quellcode v2.1.1.0 (src/rpcmining.cpp, Bitcoin-0.8-Stil, alte BIP22-Fassung). Felder:
version, previousblockhash, transactions (je data, hash, fee*, depends*, sigops*; *nur wenn die Eingaenge lesbar sind),
coinbaseaux (flags), coinbasevalue, target, mintime, mutable, noncerange, sigoplimit, sizelimit, curtime, bits, height.
- KEIN `rules`, KEIN `longpollid`, KEIN `txid`-Feld (die Transaktions-ID heisst hier `hash`), KEIN SegWit, KEIN Proposal-Modus.
- Aufruf ohne Parameter. Die Node braucht ein Wallet (pMiningKey), laeuft also OHNE `-disablewallet`; der Pool benutzt
  davon nichts und baut die Coinbase selbst (docs/03-node.md).
- `coinbasevalue` = Subvention PLUS Gebuehren (siehe coinbase.py). Die Coinbase hat keine Pflichtausgaben.
- `curtime` ist die Zeit der Node (max(Blockzeit, bereinigte Zeit)); `mintime` = Median-Zeit der letzten Bloecke + 1.
  Die Blockzeit muss mindestens so gross sein wie die Zeit jeder enthaltenen Transaktion (CheckBlock).
- Die Node verlangt mindestens einen Peer (Fehler -9) und keinen Initial Block Download (Fehler -10).
- Block-Version: ab Protokoll V3 (seit Mai 2016) verlangt die Node Version >= 7 (AcceptBlock).
"""
from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from demcommon.rpc import (RPC_CLIENT_IN_INITIAL_DOWNLOAD, RPC_CLIENT_NOT_CONNECTED, RpcClient,
                           RpcError, RpcWarmup)

from .target import check_pow_bits, compact_to_target, target_hex

MIN_BLOCK_VERSION = 7  # AcceptBlock: "reject too old nVersion" ab Protokoll V3


class TemplateError(Exception):
    """Vorlage unbrauchbar. `code` ist ein stabiler, maschinenlesbarer Grund."""

    def __init__(self, code: str, message: str = ""):
        super().__init__(f"{code}: {message}" if message else code)
        self.code = code


class TemplateNotReady(Exception):
    """Node kann (noch) keine Vorlage liefern: Warmup, keine Peers oder IBD."""


@dataclass(frozen=True)
class TemplateTx:
    data: str   # komplette Transaktion als Hex (inkl. Zeitfeld und Kommentar)
    txid: str   # Anzeigeformat (Big-Endian-Hex); die Node nennt es `hash`
    wtxid: str  # gleich txid (kein SegWit)
    fee: int
    weight: int
    sigops: int
    ntime: int = 0  # Zeitfeld der Transaktion (Bytes 4..8 der Serialisierung)


@dataclass(frozen=True)
class BlockTemplate:
    version: int
    prev_hash: str          # Anzeigeformat
    height: int
    bits: int
    bits_hex: str
    target: int
    coinbase_value: int     # kleinste Einheit (1 DEM = 1.000.000), Subvention plus Gebuehren
    curtime: int
    mintime: int
    transactions: tuple[TemplateTx, ...]
    template_id: str
    noncerange: str = "00000000ffffffff"
    sigoplimit: int | None = None
    sizelimit: int | None = None
    mutable: tuple[str, ...] = ()
    rules: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def target_hex(self) -> str:
        return target_hex(self.target)

    @property
    def total_fees(self) -> int:
        """Nur zur Anzeige (Teil von coinbase_value)."""
        return sum(t.fee for t in self.transactions)

    @property
    def miner_value(self) -> int:
        """Alles geht an die Auszahladresse (keine Pflichtausgaben)."""
        return self.coinbase_value


def _is_hex(s: object, nbytes: int | None = None) -> bool:
    if not isinstance(s, str) or len(s) % 2:
        return False
    try:
        raw = bytes.fromhex(s)
    except ValueError:
        return False
    return nbytes is None or len(raw) == nbytes


def _int(raw: dict, key: str, *, minimum: int | None = None) -> int:
    v = raw.get(key)
    if isinstance(v, bool) or not isinstance(v, int):
        raise TemplateError("bad-field", f"{key} missing or not an integer")
    if minimum is not None and v < minimum:
        raise TemplateError("bad-field", f"{key} below {minimum}")
    return v


def parse_template(raw: dict, *, pow_limit: int | None = None) -> BlockTemplate:
    if not isinstance(raw, dict):
        raise TemplateError("bad-template", "not an object")
    warnings: list[str] = []

    version = _int(raw, "version")
    if version < MIN_BLOCK_VERSION:
        raise TemplateError("bad-version", f"version {version} < {MIN_BLOCK_VERSION}; the node would reject the block")
    height = _int(raw, "height", minimum=1)
    coinbase_value = _int(raw, "coinbasevalue", minimum=1)
    curtime = _int(raw, "curtime", minimum=1)
    mintime = _int(raw, "mintime", minimum=1)
    if curtime < mintime:
        raise TemplateError("bad-time", "curtime below mintime")

    prev = raw.get("previousblockhash")
    if not _is_hex(prev, 32):
        raise TemplateError("bad-field", "previousblockhash must be 64 hex chars")

    bits_hex = raw.get("bits")
    if not isinstance(bits_hex, str) or len(bits_hex) != 8 or not _is_hex(bits_hex):
        raise TemplateError("bad-bits", "bits must be 8 hex chars")
    bits = int(bits_hex, 16)
    comp = compact_to_target(bits)
    if pow_limit is not None:
        ok, why = check_pow_bits(bits, pow_limit)
        if not ok:
            raise TemplateError("bad-bits", f"bits fail CheckProofOfWork preconditions ({why})")
    elif comp.negative or comp.overflow or comp.target == 0:
        raise TemplateError("bad-bits", "negative, zero or overflowing target")

    tgt = raw.get("target")
    if tgt is not None:
        if not _is_hex(tgt, 32):
            raise TemplateError("bad-field", "target must be 64 hex chars")
        if int(tgt, 16) != comp.target:
            raise TemplateError("target-bits-mismatch", "target does not equal SetCompact(bits)")

    if raw.get("noncerange", "00000000ffffffff") != "00000000ffffffff":
        raise TemplateError("bad-field", "unexpected noncerange")

    txs: list[TemplateTx] = []
    max_tx_time = 0
    for i, t in enumerate(raw.get("transactions") or []):
        if not isinstance(t, dict) or not _is_hex(t.get("data")) or not _is_hex(t.get("hash"), 32):
            raise TemplateError("bad-tx", f"transaction {i} malformed")
        data = bytes.fromhex(t["data"])
        if len(data) < 8:
            raise TemplateError("bad-tx", f"transaction {i} too short")
        tx_time = int.from_bytes(data[4:8], "little")
        max_tx_time = max(max_tx_time, tx_time)
        txs.append(TemplateTx(t["data"], t["hash"], t["hash"], int(t.get("fee", 0)), 0, int(t.get("sigops", 0)), tx_time))
    if max_tx_time > curtime:
        raise TemplateError("bad-time", "a template transaction is newer than curtime; the block time would be earlier than the transaction time")

    if "default_witness_commitment" in raw or "rules" in raw or "coinbasetxn" in raw or "minerfund" in raw:
        raise TemplateError("unsupported-template", "the template contains fields this pool does not know (rules, SegWit or coinbase requirements)")

    tid = hashlib.sha256(
        f"{prev}|{bits_hex}|{version}|{coinbase_value}|{','.join(t.txid for t in txs)}".encode()
    ).hexdigest()[:16]

    return BlockTemplate(
        version=version, prev_hash=prev, height=height, bits=bits, bits_hex=bits_hex, target=comp.target,
        coinbase_value=coinbase_value, curtime=curtime, mintime=mintime,
        transactions=tuple(txs), template_id=tid,
        sigoplimit=raw.get("sigoplimit"), sizelimit=raw.get("sizelimit"),
        mutable=tuple(raw.get("mutable") or ()), rules=tuple(raw.get("rules") or ()), warnings=tuple(warnings),
    )


def fetch_template(rpc: RpcClient, *, timeout: float | None = None,
                   pow_limit: int | None = None) -> BlockTemplate:
    """Blockierend. Fuer asyncio: asyncio.to_thread(fetch_template, ...)."""
    # eMark kennt weder Long-Poll noch `rules`: der Aufruf bleibt ohne Parameter.
    try:
        raw = rpc.call("getblocktemplate", [], timeout=timeout)
    except RpcWarmup as exc:
        raise TemplateNotReady(f"node warming up: {exc.message}") from None
    except RpcError as exc:
        if exc.code == RPC_CLIENT_NOT_CONNECTED:
            raise TemplateNotReady(f"node not connected: {exc.message}") from None
        if exc.code == RPC_CLIENT_IN_INITIAL_DOWNLOAD:
            raise TemplateNotReady(f"initial block download: {exc.message}") from None
        raise
    return parse_template(raw, pow_limit=pow_limit)


def interpret_submit_result(result: object) -> tuple[bool, str]:
    """Ergebnis von `submitblock` der eMark-Node: null = angenommen, "rejected" = abgelehnt.

    Achtung: `ProcessBlock` meldet auch dann Erfolg (null), wenn der Block nur als Waise gespeichert wurde. Der Pool
    bestaetigt eine Annahme deshalb zusaetzlich ueber die Kette (siehe submitter.py).
    """
    if result is None:
        return True, "accepted"
    if isinstance(result, str):
        return False, result
    return False, f"unexpected-result-type:{type(result).__name__}"


def now() -> float:
    return time.time()
