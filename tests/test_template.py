import unittest

from fake_node import FakeNode, FakeRpcError, PASSWORD, USER
from gbt_fixture import PREV_A, PREV_B, gbt
from demcommon.rpc import RpcClient, RpcError
from dempool.target import POW_LIMIT
from dempool.template import (TemplateError, TemplateNotReady, fetch_template, interpret_submit_result,
                              parse_template)


def code_of(fn):
    with unittest.TestCase().assertRaises(TemplateError) as ctx:
        fn()
    return ctx.exception.code


class ParseTest(unittest.TestCase):
    def test_valid_template(self):
        t = parse_template(gbt(txs=(1, 2)), pow_limit=POW_LIMIT["main"])
        self.assertEqual((t.version, t.height, t.bits_hex), (7, 1000, "1d00ffff"))
        self.assertEqual(t.target_hex, "00000000ffff" + "0" * 52)
        self.assertEqual(t.prev_hash, PREV_A)
        self.assertEqual(len(t.transactions), 2)
        self.assertEqual(t.warnings, ())

    def test_all_value_goes_to_the_miner(self):
        t = parse_template(gbt())
        self.assertEqual(t.warnings, ())
        self.assertEqual(t.miner_value, t.coinbase_value)

    def test_templates_with_unknown_fields_are_refused(self):
        """Nennt eine kuenftige Node Regeln, SegWit oder Coinbase-Vorgaben, baut der Pool keinen (womoeglich ungueltigen) Block."""
        for extra in ({"rules": ["csv"]}, {"coinbasetxn": {"data": "00"}}, {"minerfund": {"script": "00"}},
                      {"default_witness_commitment": "6a24aa21a9ed" + "00" * 32}):
            self.assertEqual(code_of(lambda e=extra: parse_template(gbt(**e))), "unsupported-template")

    def test_mainnet_genesis_bits_are_accepted(self):
        t = parse_template(gbt(bits="1e00ffff"), pow_limit=POW_LIMIT["main"])
        self.assertEqual(t.target_hex, "000000ffff" + "0" * 54)

    def test_transaction_time_is_read_and_may_not_exceed_curtime(self):
        t = parse_template(gbt(txs=(1,)))
        self.assertEqual(t.transactions[0].ntime, 1_699_999_900)
        d = gbt(txs=(1,))
        d["transactions"][0]["data"] = d["transactions"][0]["data"][:8] + (1_700_000_001).to_bytes(4, "little").hex() + d["transactions"][0]["data"][16:]
        self.assertEqual(code_of(lambda: parse_template(d)), "bad-time")

    def test_fees_are_part_of_coinbase_value(self):
        t = parse_template(gbt(txs=(1, 2, 3), coinbasevalue=12_500_300), pow_limit=POW_LIMIT["main"])
        self.assertEqual(t.total_fees, 300)
        self.assertEqual(t.coinbase_value, 12_500_300)

    def test_rejects_old_version(self):
        self.assertEqual(code_of(lambda: parse_template(gbt(version=6))), "bad-version")

    def test_rejects_target_bits_mismatch(self):
        bad = gbt(target="00000000fffe" + "0" * 52)
        self.assertEqual(code_of(lambda: parse_template(bad)), "target-bits-mismatch")

    def test_target_may_be_missing(self):
        d = gbt()
        del d["target"]
        self.assertEqual(parse_template(d).target_hex, "00000000ffff" + "0" * 52)

    def test_rejects_bad_bits(self):
        for bits in ("1d00ff", "zzzzzzzz", "1d00ffff00"):
            d = gbt()
            d["bits"] = bits
            self.assertEqual(code_of(lambda d=d: parse_template(d)), "bad-bits", bits)

    def test_rejects_bits_above_powlimit_for_chain(self):
        # 0x1f00ffff ist fuer Mainnet ueber powLimit (2^232), fuer Testnet (2^240) und Regtest (2^248) erlaubt
        self.assertEqual(code_of(lambda: parse_template(gbt(bits="1f00ffff"), pow_limit=POW_LIMIT["main"])), "bad-bits")
        parse_template(gbt(bits="1f00ffff"), pow_limit=POW_LIMIT["test"])
        parse_template(gbt(bits="1f00ffff"), pow_limit=POW_LIMIT["regtest"])

    def test_rejects_malformed_fields(self):
        cases = [
            gbt(previousblockhash="zz" * 32),
            gbt(previousblockhash="11" * 31),
            gbt(target="00"),
            gbt(coinbasevalue=0),
            gbt(height=0),
            gbt(curtime=10, mintime=20),
            gbt(noncerange="0000ffff"),
        ]
        for d in cases:
            with self.assertRaises(TemplateError):
                parse_template(d)

    def test_rejects_malformed_transaction(self):
        d = gbt(txs=(1,))
        d["transactions"][0]["hash"] = "abcd"
        self.assertEqual(code_of(lambda: parse_template(d)), "bad-tx")

    def test_template_id_depends_on_content_not_time(self):
        a = parse_template(gbt(txs=(1,)))
        b = parse_template(gbt(txs=(1,), curtime=1_700_000_100))
        c = parse_template(gbt(txs=(1, 2)))
        d = parse_template(gbt(txs=(1,), coinbasevalue=312_000_000))
        e = parse_template(gbt(txs=(1,), prev=PREV_B))
        self.assertEqual(a.template_id, b.template_id)
        self.assertNotEqual(len({a.template_id, c.template_id, d.template_id, e.template_id}), 1)
        self.assertEqual(len({a.template_id, c.template_id, d.template_id, e.template_id}), 4)

    def test_not_an_object(self):
        self.assertEqual(code_of(lambda: parse_template([])), "bad-template")


class FetchTest(unittest.TestCase):
    def client(self, fake):
        return RpcClient(fake.url, USER, PASSWORD, timeout=3)

    def test_sends_no_parameters_at_all(self):
        """eMark kennt weder `rules` noch Long-Poll: der Aufruf bleibt leer."""
        with FakeNode() as fake:
            fake.handlers["getblocktemplate"] = lambda p: gbt()
            fetch_template(self.client(fake))
            self.assertEqual(fake.calls[-1][1], [])

    def test_not_connected_and_ibd_are_not_ready(self):
        with FakeNode() as fake:
            for code in (-9, -10, -28):
                def boom(_p, code=code):
                    raise FakeRpcError(code, "x")
                fake.handlers["getblocktemplate"] = boom
                with self.assertRaises(TemplateNotReady):
                    fetch_template(self.client(fake))

    def test_other_errors_propagate(self):
        with FakeNode() as fake:
            def boom(_p):
                raise FakeRpcError(-8, "bad")
            fake.handlers["getblocktemplate"] = boom
            with self.assertRaises(RpcError):
                fetch_template(self.client(fake))


class SubmitResultTest(unittest.TestCase):
    def test_only_null_is_success(self):
        self.assertEqual(interpret_submit_result(None), (True, "accepted"))
        for r in ("rejected", "duplicate", "inconclusive"):
            self.assertEqual(interpret_submit_result(r), (False, r))
        self.assertFalse(interpret_submit_result({"a": 1})[0])
        self.assertFalse(interpret_submit_result(True)[0])


if __name__ == "__main__":
    unittest.main()
