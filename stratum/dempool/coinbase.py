"""Coinbase-Konstruktion fuer Deutsche eMark (Quellcode v2.1.1.0, src/main.h, src/main.cpp, src/miner.cpp).

Regeln, die aus dem Quellcode gelesen wurden (an der echten Node nur im Regtest gemessen, siehe docs/LIVE-CHECKS.md):
- Transaktionsformat (CTransaction::SERIALIZE): nVersion (4) | nTime (4) | vin | vout | nLockTime (4) | strTxComment.
  Das Zeitfeld und der Kommentar (Laengenpraefix, hier leer = 0x00) gehoeren zur txid. Keine Witness-Daten.
- nVersion = 1 (CTransaction::CURRENT_VERSION).
- Zeitregeln: Der Blockzeitstempel darf NICHT frueher als der Zeitstempel einer Transaktion sein (CheckBlock) und hoechstens
  15 Sekunden NACH dem Zeitstempel der Coinbase liegen (AcceptBlock, FutureDrift). Deshalb steht die Zeit der Coinbase im
  Job fest auf der Zeit des Jobs (`ntime`), und der Pool laesst keine ntime-Aenderung zu.
- Eingang: prevout null (32 Nullbytes, Index 0xffffffff), Sequence 0xffffffff.
- scriptSig beginnt mit `CScript() << nHeight` und ist 2..100 Byte lang (AcceptBlock / CheckTransaction).
- Genau eine Ausgabe: der gesamte `coinbasevalue` der Vorlage. Bei eMark ist das Subvention PLUS Gebuehren
  (GetProofOfWorkReward(nFees, nHeight), ConnectBlock prueft `GetValueOut() <= nReward`). Pflichtausgaben gibt es nicht.
Die txid (Merkle-Blatt) ist der doppelte SHA-256 der Serialisierung.
"""
from __future__ import annotations

from dataclasses import dataclass

from .merkle import dsha256

TX_VERSION = 1
SEQUENCE_FINAL = 0xFFFFFFFF
MAX_SCRIPTSIG = 100
MIN_SCRIPTSIG = 2
MAX_PUSH = 75                  # einfacher Push-Opcode
DEFAULT_TAG = b"/dem-solo/"


class CoinbaseError(Exception):
    pass


def varint(n: int) -> bytes:
    if n < 0xFD:
        return bytes([n])
    if n <= 0xFFFF:
        return b"\xfd" + n.to_bytes(2, "little")
    if n <= 0xFFFFFFFF:
        return b"\xfe" + n.to_bytes(4, "little")
    return b"\xff" + n.to_bytes(8, "little")


def scriptnum_serialize(n: int) -> bytes:
    """CScriptNum::serialize (little-endian, Vorzeichenbit im hoechsten Byte)."""
    if n == 0:
        return b""
    neg = n < 0
    absv = -n if neg else n
    out = bytearray()
    while absv:
        out.append(absv & 0xFF)
        absv >>= 8
    if out[-1] & 0x80:
        out.append(0x80 if neg else 0x00)
    elif neg:
        out[-1] |= 0x80
    return bytes(out)


def script_push_int(n: int) -> bytes:
    """CScript::push_int64: OP_1NEGATE, OP_1..OP_16, OP_0, sonst Daten-Push."""
    if n == -1 or 1 <= n <= 16:
        return bytes([n + 0x50])
    if n == 0:
        return b"\x00"
    data = scriptnum_serialize(n)
    return bytes([len(data)]) + data


@dataclass(frozen=True)
class CoinbaseParts:
    coinb1: bytes
    coinb2: bytes
    extranonce1_size: int
    extranonce2_size: int
    height: int
    value: int                              # coinbasevalue der Vorlage = Wert der einzigen Ausgabe
    ntime: int                              # Zeitfeld der Coinbase (txid-relevant)

    @property
    def extranonce_size(self) -> int:
        return self.extranonce1_size + self.extranonce2_size


def _validate_tag(tag: bytes) -> bytes:
    if not isinstance(tag, (bytes, bytearray)) or any(b < 0x20 or b > 0x7E for b in tag) or len(tag) > 40:
        raise CoinbaseError("tag must be printable ASCII, max 40 bytes")
    return bytes(tag)


def build_coinbase_parts(*, height: int, coinbase_value: int, payout_script: bytes, ntime: int,
                         extranonce1_size: int = 4, extranonce2_size: int = 4,
                         tag: bytes = DEFAULT_TAG) -> CoinbaseParts:
    if not isinstance(height, int) or height < 1:
        raise CoinbaseError("height must be >= 1")
    if not isinstance(coinbase_value, int) or isinstance(coinbase_value, bool) or not 0 < coinbase_value < 2**63:
        raise CoinbaseError("coinbase value out of range")
    if not isinstance(ntime, int) or isinstance(ntime, bool) or not 0 < ntime <= 0xFFFFFFFF:
        raise CoinbaseError("ntime must be a uint32")
    if not payout_script or len(payout_script) > 100:
        raise CoinbaseError("invalid payout script")
    if not 1 <= extranonce1_size <= 8 or not 2 <= extranonce2_size <= 8:
        raise CoinbaseError("invalid extranonce sizes")
    tag = _validate_tag(tag)

    pushed = len(tag) + extranonce1_size + extranonce2_size
    if pushed > MAX_PUSH:
        raise CoinbaseError("tag plus extranonce too long for a single push")
    height_push = script_push_int(height)
    script_sig_len = len(height_push) + 1 + pushed
    if not MIN_SCRIPTSIG <= script_sig_len <= MAX_SCRIPTSIG:
        raise CoinbaseError(f"scriptSig length {script_sig_len} outside {MIN_SCRIPTSIG}..{MAX_SCRIPTSIG}")

    coinb1 = (TX_VERSION.to_bytes(4, "little") + ntime.to_bytes(4, "little") + b"\x01" + b"\x00" * 32 + b"\xff\xff\xff\xff"
              + varint(script_sig_len) + height_push + bytes([pushed]) + tag)
    coinb2 = (SEQUENCE_FINAL.to_bytes(4, "little") + b"\x01" + coinbase_value.to_bytes(8, "little")
              + varint(len(payout_script)) + payout_script
              + b"\x00\x00\x00\x00"      # nLockTime
              + b"\x00")                    # strTxComment: leer (Laengenpraefix 0)
    return CoinbaseParts(coinb1, coinb2, extranonce1_size, extranonce2_size, height, coinbase_value, ntime)


def assemble_coinbase(parts: CoinbaseParts, extranonce1: bytes, extranonce2: bytes) -> bytes:
    """Komplette Coinbase-Transaktion (so steht sie im Block)."""
    if len(extranonce1) != parts.extranonce1_size or len(extranonce2) != parts.extranonce2_size:
        raise CoinbaseError("extranonce size mismatch")
    return parts.coinb1 + extranonce1 + extranonce2 + parts.coinb2


def coinbase_txid(tx: bytes) -> bytes:
    """txid in interner Byte-Reihenfolge."""
    return dsha256(tx)
