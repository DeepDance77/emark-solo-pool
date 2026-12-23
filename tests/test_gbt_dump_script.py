"""scripts/gbt_dump.py und scripts/node_address_check.py gegen die simulierte Node: Ablauf und Ausgabe.
Die simulierte Node ersetzt NICHT die echte eMark-Node; sie zeigt nur, dass die Skripte korrekt aufgebaut sind."""
import contextlib
import io
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from fake_node import FakeNode, PASSWORD, USER, synced_node          # noqa: E402
from gbt_fixture import gbt                                          # noqa: E402


class GbtDumpScriptTest(unittest.TestCase):
    def run_dump(self, args, handler=None):
        import gbt_dump
        with FakeNode() as fake:
            synced_node(fake)
            fake.handlers["getblocktemplate"] = handler or (lambda p: gbt(txs=(1,)))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = gbt_dump.main(["--rpc-url", fake.url, "--rpc-user", USER, "--rpc-password", PASSWORD] + args)
            return code, buf.getvalue(), fake.calls

    def test_dump_shows_raw_answer_and_parse_result(self):
        code, out, calls = self.run_dump([])
        self.assertEqual(code, 0, out)
        self.assertIn("JA.", out)
        self.assertIn("Anteil fuer die Auszahladresse", out)
        self.assertNotIn(PASSWORD, out)
        self.assertIn("<1 Transaktionen>", out)
        self.assertEqual([c for c in calls if c[0] == "getblocktemplate"][0][1], [])      # ohne Parameter, wie der Pool

    def test_unparseable_template_is_reported(self):
        code, out, _ = self.run_dump([], lambda p: gbt(rules=["csv"]))
        self.assertEqual(code, 1)
        self.assertIn("NEIN:", out)


class NodeAddressCheckTest(unittest.TestCase):
    def test_refuses_a_node_that_is_not_on_mainnet(self):
        import node_address_check
        with FakeNode() as fake:
            synced_node(fake, chain="regtest")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                code = node_address_check.main(["--rpc-url", fake.url, "--rpc-user", USER, "--rpc-password", PASSWORD])
        self.assertEqual(code, 2)
        self.assertIn("Mainnet", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
