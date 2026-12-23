"""Header-/Hash-Tests gegen echte eMark-Daten.

Konstanten stammen aus src/chainparams.cpp (eMark v2.5.0): CreateGenesisBlock(...) und die dort
per assert fest verdrahteten Hashes. Das ist eine Referenz, die unabhaengig von diesem Projekt ist.
"""
import struct
import unittest

from dempool import coinbase as C
from dempool.header import (HEADER_SIZE, apply_version_bits, hash_display, hash_to_int, header_hash,
                            pack_header)
from dempool.merkle import dsha256, display_to_internal, internal_to_display
from dempool.shares import share_target
from dempool.target import DIFF1_TARGET, compact_to_target

MERKLE = "2886b81c1844a342c3c17baf1abc809f37d7b41e375cdfef294be6812f713f04"
TIMESTAMP = b"Cointelegraph 11/06/2020 Fed calling for more stimulus is code for buy Bitcoin"
GENESIS_PUBKEY = bytes.fromhex("04a745e457e294def66d9a71fcf99e182a9073362b0d5c7c85dce406f63d3048465f3a1a63d534f7181552fecd64efa6b2d7e9c7469890436fd81c5d660375c4e6")

# (Name, nTime, nNonce, nBits, erwarteter Block-Hash). Testnet und Regtest teilen sich dieselbe Genesis (src/chainparams.cpp, v2.5.0).
GENESIS = [
    ("mainnet", 1605846920, 1588083351, 0x1D00FFFF,
     "0000000090ae6bab6c2abd99179a7632b84f286f876def641dd35c3221eee7be"),
    ("testnet/regtest", 1605899705, 2509547857, 0x1D00FFFF,
     "0000000053b9649341c2628edb2516993a9dd54ac5ffeb7a68ef6552d6b6ac7b"),
]


def genesis_tx() -> bytes:
    """Genesis-Transaktion wie in CreateGenesisBlock (Quellcode v2.5.0): Version 1, ohne nTime, Wert 10000 DEM."""
    push_ts = bytes([len(TIMESTAMP)]) if len(TIMESTAMP) < 76 else bytes([0x4C, len(TIMESTAMP)])   # OP_PUSHDATA1 ab 76 Byte
    script_sig = (C.script_push_int(486604799)                    # CScript() << 486604799
                  + bytes([1]) + C.scriptnum_serialize(4)          # << CScriptNum(4)
                  + push_ts + TIMESTAMP)                           # << Zeitstempeltext
    script_pubkey = bytes([len(GENESIS_PUBKEY)]) + GENESIS_PUBKEY + b"\xac"   # <Pubkey> OP_CHECKSIG
    return (struct.pack("<I", 1)                                   # nVersion
            + b"\x01" + b"\x00" * 32 + b"\xff\xff\xff\xff" + C.varint(len(script_sig)) + script_sig
            + b"\xff\xff\xff\xff"                                  # nSequence
            + b"\x01" + struct.pack("<q", 10000 * 10**8) + C.varint(len(script_pubkey)) + script_pubkey
            + struct.pack("<I", 0))                                # nLockTime


class GenesisReferenceTest(unittest.TestCase):
    def test_genesis_merkle_root_matches_core(self):
        """Prueft SHA256d, Serialisierung (Version 1 mit nTime), CScript-Pushes und Byte-Reihenfolge."""
        txid = dsha256(genesis_tx())
        self.assertEqual(internal_to_display(txid), MERKLE)

    def test_genesis_block_hashes_match_core(self):
        for name, ntime, nonce, bits, expected in GENESIS:
            header = pack_header(1, b"\x00" * 32, display_to_internal(MERKLE), ntime, bits, nonce)
            self.assertEqual(len(header), HEADER_SIZE)
            self.assertEqual(hash_display(header_hash(header)), expected, name)

    def test_genesis_hashes_meet_their_own_target(self):
        for name, ntime, nonce, bits, _ in GENESIS:
            header = pack_header(1, b"\x00" * 32, display_to_internal(MERKLE), ntime, bits, nonce)
            self.assertLessEqual(hash_to_int(header_hash(header)), compact_to_target(bits).target, name)

    def test_changing_any_field_breaks_the_hash(self):
        name, ntime, nonce, bits, expected = GENESIS[0]
        base = dict(version=1, prev_internal=b"\x00" * 32, merkle_internal=display_to_internal(MERKLE),
                    ntime=ntime, nbits=bits, nonce=nonce)
        for field, value in (("version", 2), ("ntime", ntime + 1), ("nbits", bits - 1), ("nonce", nonce + 1),
                             ("prev_internal", b"\x01" + b"\x00" * 31), ("merkle_internal", b"\x00" * 32)):
            h = hash_display(header_hash(pack_header(**{**base, field: value})))
            self.assertNotEqual(h, expected, field)

    def test_wrong_byte_order_would_not_match(self):
        """Dokumentiert, warum die Reihenfolge wichtig ist: Anzeige-Merkle statt interner Reihenfolge."""
        name, ntime, nonce, bits, expected = GENESIS[0]
        wrong = pack_header(1, b"\x00" * 32, bytes.fromhex(MERKLE), ntime, bits, nonce)
        self.assertNotEqual(hash_display(header_hash(wrong)), expected)


class HeaderLayoutTest(unittest.TestCase):
    def test_field_positions_little_endian(self):
        prev, merkle = bytes(range(32)), bytes(range(32, 64))
        h = pack_header(6, prev, merkle, 0x65A1B2C3, 0x1D00FFFF, 0xDEADBEEF)
        self.assertEqual(h[0:4], b"\x06\x00\x00\x00")
        self.assertEqual(h[4:36], prev)
        self.assertEqual(h[36:68], merkle)
        self.assertEqual(h[68:72], bytes.fromhex("c3b2a165"))
        self.assertEqual(h[72:76], bytes.fromhex("ffff001d"))
        self.assertEqual(h[76:80], bytes.fromhex("efbeadde"))

    def test_hash_value_and_display(self):
        digest = bytes(range(32))
        self.assertEqual(hash_display(digest), bytes(reversed(range(32))).hex())
        self.assertEqual(hash_to_int(digest), int.from_bytes(digest, "little"))
        zeros_first = b"\xff" * 28 + b"\x00" * 4     # hohe Bytes null -> kleiner Wert, Anzeige beginnt mit Nullen
        self.assertTrue(hash_display(zeros_first).startswith("00000000"))
        self.assertLess(hash_to_int(zeros_first), 2**224)

    def test_input_validation(self):
        ok = dict(version=6, prev_internal=b"\x00" * 32, merkle_internal=b"\x00" * 32, ntime=1, nbits=1, nonce=1)
        pack_header(**ok)
        for bad in (dict(version=-1), dict(version=2**31), dict(prev_internal=b"\x00" * 31),
                    dict(merkle_internal=b""), dict(ntime=2**32), dict(nbits=-1), dict(nonce=2**32)):
            with self.assertRaises(ValueError, msg=bad):
                pack_header(**{**ok, **bad})
        with self.assertRaises(ValueError):
            header_hash(b"\x00" * 79)


class VersionBitsTest(unittest.TestCase):
    MASK = 0x1FFFE000

    def test_none_keeps_job_version(self):
        self.assertEqual(apply_version_bits(6, None, self.MASK), 6)

    def test_rolled_bits_replace_only_masked_bits(self):
        self.assertEqual(apply_version_bits(6, 0x00002000, self.MASK), 0x2006)
        self.assertEqual(apply_version_bits(6, 0x1FFFE000, self.MASK), 0x1FFFE006)
        self.assertEqual(apply_version_bits(6, 0xFFFFFFFF, self.MASK), 0x1FFFE006)   # ausserhalb der Maske ignoriert

    def test_rolling_never_drops_below_version_6(self):
        for vb in (0, 0x2000, 0x1FFFE000, 0xFFFFFFFF, 0x12345678):
            self.assertGreaterEqual(apply_version_bits(6, vb, self.MASK), 6)

    def test_zero_mask_ignores_bits(self):
        self.assertEqual(apply_version_bits(6, 0x2000, 0), 6)


class ShareTargetTest(unittest.TestCase):
    def test_reference_points(self):
        self.assertEqual(share_target(1), DIFF1_TARGET)
        self.assertEqual(share_target(2), DIFF1_TARGET // 2)
        self.assertEqual(share_target(0.5), DIFF1_TARGET * 2)
        self.assertEqual(share_target(256), DIFF1_TARGET >> 8)

    def test_exact_for_large_values_no_float_rounding(self):
        self.assertEqual(share_target(2**40), DIFF1_TARGET >> 40)
        self.assertEqual(share_target(1_000_000), DIFF1_TARGET // 1_000_000)

    def test_monotonic_and_capped(self):
        values = [share_target(d) for d in (0.001, 0.5, 1, 7, 1000, 1e9)]
        self.assertEqual(values, sorted(values, reverse=True))
        self.assertEqual(share_target(1e-300), 2**256 - 1)

    def test_invalid(self):
        for bad in (0, -1, float("nan"), float("inf"), "1", None, True):
            with self.assertRaises(ValueError, msg=bad):
                share_target(bad)


if __name__ == "__main__":
    unittest.main()
