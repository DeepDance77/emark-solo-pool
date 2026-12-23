"""getblocktemplate-Antwort fuer Tests. Die Feldmenge folgt dem QUELLCODE der eMark-Node v2.1.1.0 (src/rpcmining.cpp, alte
BIP22-Fassung: kein `rules`, kein `longpollid`, Transaktions-ID im Feld `hash`); die Werte (Hoehe, Hashes, Betrag) sind erfunden.
Die Target-Werte stehen hier ABSICHTLICH fest (nicht aus dempool berechnet), damit der Test nicht zirkulaer ist.
"""
import struct

KNOWN_TARGETS = {
    "1d00ffff": "00000000ffff" + "0" * 52,
    "1e00ffff": "000000ffff" + "0" * 54,   # Mainnet-Genesis-Bits von eMark (2^232)
    "20123456": "123456" + "0" * 58,
    "1f00ffff": "0000ffff" + "0" * 56,   # 2^240: im Test mit Python-SHA256d in ca. 65.000 Versuchen zu treffen
    "2000ffff": "00ffff" + "0" * 58,   # eMark-Regtest-Genesis-Bits (2^248): jeder 256. Hash trifft
}
PREV_A = "11" * 32
PREV_B = "22" * 32


def tx(n: int, fee: int = 100, tx_time: int = 1_699_999_900) -> dict:
    """Eine undurchsichtige, aber lang genug Transaktion: Version 1 | nTime | Rest (Hex). `hash` ist die Transaktions-ID."""
    data = struct.pack("<II", 1, tx_time) + bytes([n]) * 12
    return {"data": data.hex(), "hash": f"{n:02x}" * 32, "depends": [], "fee": fee, "sigops": 4}


def gbt(height=1000, prev=PREV_A, bits="1d00ffff", coinbasevalue=12_500_000, txs=(), curtime=1_700_000_000,
        mintime=1_699_999_000, **over) -> dict:
    """Felder nach dem Quellcode von getblocktemplate (eMark v2.1.1.0, src/rpcmining.cpp). Die echte Antwort wird im Regtest
    von scripts/gbt_dump.py und dem CI-Test gemessen (docs/LIVE-CHECKS.md); diese Werte sind erfunden."""
    d = {
        "version": 7,
        "previousblockhash": prev, "transactions": [tx(n) for n in txs], "coinbaseaux": {"flags": ""},
        "coinbasevalue": coinbasevalue,
        "target": KNOWN_TARGETS[bits], "mintime": mintime, "mutable": ["time", "transactions", "prevblock"],
        "noncerange": "00000000ffffffff", "sigoplimit": 20000, "sizelimit": 1000000,
        "curtime": curtime, "bits": bits, "height": height,
    }
    d.update(over)
    return d
