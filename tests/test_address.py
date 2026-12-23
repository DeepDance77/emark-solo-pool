import hashlib
import os
import unittest

from fake_node import FakeNode, FakeRpcError, PASSWORD, USER
from demcommon.rpc import RpcClient
from dempool import address as A

B58 = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode(version: int, payload: bytes) -> str:
    raw = bytes([version]) + payload
    raw += hashlib.sha256(hashlib.sha256(raw).digest()).digest()[:4]
    num = int.from_bytes(raw, "big")
    out = ""
    while num:
        num, rem = divmod(num, 58)
        out = B58[rem] + out
    return "1" * (len(raw) - len(raw.lstrip(b"\x00"))) + out


def dem_addr(kind: str, payload: bytes, net: str = "main") -> str:
    """eMark-Adresse mit der vom Produktionscode unabhaengigen Base58-Umsetzung (Versionsbytes aus src/chainparams.cpp)."""
    version = {"main": {"p2pkh": 53, "p2sh": 30}, "test": {"p2pkh": 111, "p2sh": 196}, "regtest": {"p2pkh": 111, "p2sh": 196}}[net][kind]
    return b58encode(version, payload)


HASH = bytes.fromhex("76a04053bda0a88bda5177b86a15c3b29f559873")


class Base58Test(unittest.TestCase):
    def test_base58_wiki_example(self):
        self.assertEqual(A.base58check_decode("16UwLL9Risc3QfPqBUvKofHmBQ7wMtjvM"),
                         (0, bytes.fromhex("010966776006953d5567439e5e39f86a0d273bee")))

    def test_base58_bad_checksum_and_chars(self):
        for bad in ("16UwLL9Risc3QfPqBUvKofHmBQ7wMtjvN", "16UwLL9Risc3QfPqBUvKofHmBQ7wMtjv0", "1", ""):
            with self.assertRaises(A.AddressError):
                A.base58check_decode(bad)


class AddressTest(unittest.TestCase):
    def test_mainnet_p2pkh_and_p2sh_scripts(self):
        pk = A.decode_address(dem_addr("p2pkh", HASH), "main")
        self.assertEqual((pk.kind, pk.script), ("p2pkh", b"\x76\xa9\x14" + HASH + b"\x88\xac"))
        sh = A.decode_address(dem_addr("p2sh", HASH), "main")
        self.assertEqual((sh.kind, sh.script), ("p2sh", b"\xa9\x14" + HASH + b"\x87"))

    def test_mainnet_addresses_start_with_n_and_d(self):
        # Versionsbyte 53 ergibt bei 20-Byte-Hash immer ein fuehrendes "N", Versionsbyte 30 (P2SH) ein "D".
        for seed in range(50):
            h = hashlib.sha256(bytes([seed])).digest()[:20]
            self.assertTrue(dem_addr("p2pkh", h).startswith("N"), seed)
            self.assertTrue(dem_addr("p2sh", h).startswith("D"), seed)
            self.assertEqual(A.decode_address(dem_addr("p2pkh", h), "main").script, b"\x76\xa9\x14" + h + b"\x88\xac")

    def test_whitespace_around_address_is_trimmed(self):
        a = dem_addr("p2pkh", HASH)
        self.assertEqual(A.decode_address("  " + a + "\n", "main").address, a)

    def test_encode_matches_independent_encoder(self):
        for net in ("main", "test", "regtest"):
            for kind in ("p2pkh", "p2sh"):
                self.assertEqual(A.encode_address(kind, HASH, net), dem_addr(kind, HASH, net))

    def test_testnet_and_regtest(self):
        self.assertEqual(A.decode_address(b58encode(111, HASH), "test").kind, "p2pkh")
        self.assertEqual(A.decode_address(b58encode(196, HASH), "regtest").kind, "p2sh")
        self.assertEqual(A.decode_address(b58encode(111, HASH), "regtest").kind, "p2pkh")

    def test_wrong_network_is_reported(self):
        cases = [(dem_addr("p2pkh", HASH, "test"), "main"), (dem_addr("p2pkh", HASH), "test")]
        for addr, net in cases:
            with self.assertRaises(A.AddressError) as ctx:
                A.decode_address(addr, net)
            self.assertIn("network", str(ctx.exception), addr)

    def test_other_coin_addresses_are_rejected(self):
        # Bitcoin P2PKH (Version 0), Bitcoin Bech32, Litecoin-P2PKH (48), Litecoin-Bech32-Beispiel
        for addr in (b58encode(0, HASH), "BC1QW508D6QEJXTDG4Y5R3ZARVARY0C5XW7KV8F3T4", b58encode(48, HASH),
                     "bitcoincash:qpm2qsznhks23z7629mms6s4cwef74vcwvy22gdx6a"):
            with self.assertRaises(A.AddressError):
                A.decode_address(addr, "main")

    def test_garbage_and_whitespace(self):
        good = dem_addr("p2pkh", HASH)
        for bad in ("", "   ", good[:-1], good + "x", "N" + "1" * 30, good[:10] + " " + good[10:], None, 5):
            with self.assertRaises(A.AddressError, msg=repr(bad)):
                A.decode_address(bad, "main")
        with self.assertRaises(A.AddressError):
            A.decode_address(good, "signet")

    def test_payload_must_be_20_bytes(self):
        with self.assertRaises(A.AddressError):
            A.decode_address(b58encode(53, HASH[:19]), "main")
        with self.assertRaises(A.AddressError):
            A.decode_address(b58encode(53, HASH + b"\x00"), "main")

    def test_legacy_wrong_version_is_rejected(self):
        with self.assertRaises(A.AddressError) as ctx:
            A.decode_address(b58encode(200, HASH), "main")
        self.assertIn("version byte", str(ctx.exception))

    def test_script_to_address_roundtrip(self):
        for kind in ("p2pkh", "p2sh"):
            t = A.decode_address(dem_addr(kind, HASH), "main")
            self.assertEqual(A.script_to_address(t.script, "main"), t.address)
        self.assertIsNone(A.script_to_address(b"\x6a\x01\x00", "main"))


class VerifyWithNodeTest(unittest.TestCase):
    def setUp(self):
        self.target = A.decode_address(dem_addr("p2pkh", HASH), "main")

    def run_with(self, handler):
        with FakeNode() as fake:
            fake.handlers["validateaddress"] = handler
            return A.verify_with_node(RpcClient(fake.url, USER, PASSWORD, timeout=3), self.target)

    def test_confirmed(self):
        """Die eMark-Node nennt nur isvalid und die normalisierte Adresse (kein scriptPubKey), siehe address.verify_with_node."""
        ok, why = self.run_with(lambda p: {"isvalid": True, "address": p[0], "ismine": False})
        self.assertTrue(ok, why)

    def test_a_changed_address_is_not_confirmed(self):
        ok, why = self.run_with(lambda p: {"isvalid": True, "address": "N" + "1" * 33})
        self.assertFalse(ok)
        self.assertIn("differs", why)

    def test_invalid_missing_field_and_errors(self):
        self.assertFalse(self.run_with(lambda p: {"isvalid": False, "error": "x"})[0])
        self.assertFalse(self.run_with(lambda p: {"isvalid": True})[0])      # ohne Adresse: nicht bestaetigt
        self.assertFalse(self.run_with(lambda p: None)[0])

        def boom(p):
            raise FakeRpcError(-5, "bad")
        self.assertFalse(self.run_with(boom)[0])


if __name__ == "__main__":
    unittest.main()
