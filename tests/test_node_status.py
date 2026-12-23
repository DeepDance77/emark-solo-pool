import unittest

from fake_node import FakeNode, FakeRpcError, PASSWORD, USER, synced_node
from demcommon.rpc import RPC_IN_WARMUP, RpcClient
from app.node_status import fetch_node_status

NOW = 1_000_300


def client(fake):
    return RpcClient(fake.url, USER, PASSWORD, timeout=2)


class NodeStatusTest(unittest.TestCase):
    def test_synced_mainnet(self):
        with FakeNode() as fake:
            synced_node(fake)
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.state, "synced")
            self.assertTrue(s.mining_ready)
            self.assertEqual((s.blocks, s.peers, s.chain), (1000, 8, "main"))
            self.assertEqual(s.tip_age_seconds, 300)
            self.assertFalse(s.ibd)
            self.assertEqual(s.degraded, [])

    def test_difficulty_and_hashrate_are_display_values(self):
        with FakeNode() as fake:
            synced_node(fake)
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.difficulty_tip, 12.5)
            self.assertEqual(s.network_hashps, 1.5e12)      # netmhashps 1.5e6 MH/s
            self.assertEqual(s.network_ghps, 1500.0)

    def test_next_target_not_invented(self):
        with FakeNode() as fake:
            synced_node(fake)
            s = fetch_node_status(client(fake), now=NOW)
            self.assertIsNone(s.next_bits)
            self.assertIsNone(s.next_target)
            self.assertIsNone(s.next_reward_units)

    def test_old_tip_is_estimated_as_initial_block_download(self):
        """Die Node hat kein IBD-Flag; eine Spitze, die aelter als 24 Stunden ist, gilt auf Mainnet als Synchronisation."""
        with FakeNode() as fake:
            synced_node(fake, blocks=400, tip_time=NOW - 3 * 86400)
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.state, "syncing")
            self.assertTrue(s.ibd)
            self.assertFalse(s.mining_ready)

    def test_chain_is_recognised_by_the_genesis_block(self):
        for chain in ("main", "test", "regtest"):
            with FakeNode() as fake:
                synced_node(fake, chain=chain)
                self.assertEqual(fetch_node_status(client(fake), now=NOW, network="main").chain, chain)

    def test_chain_falls_back_to_the_configured_network_without_genesis(self):
        with FakeNode() as fake:
            synced_node(fake, chain="regtest")
            del fake.handlers["getblockhash"]
            s = fetch_node_status(client(fake), now=NOW, network="regtest")
            self.assertEqual(s.chain, "regtest")
            self.assertIn("getblockhash", s.degraded)

    def test_no_peers_blocks_mining(self):
        with FakeNode() as fake:
            synced_node(fake, peers=0)
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.state, "no_peers")
            self.assertFalse(s.mining_ready)

    def test_no_peers_blocks_mining_on_regtest_too(self):
        """getblocktemplate der eMark-Node verlangt auf JEDER Kette mindestens einen Peer (rpcmining.cpp)."""
        with FakeNode() as fake:
            synced_node(fake, chain="regtest", peers=0)
            self.assertFalse(fetch_node_status(client(fake), now=NOW).mining_ready)

    def test_warmup(self):
        with FakeNode() as fake:
            def warm(_p):
                raise FakeRpcError(RPC_IN_WARMUP, "Verifying blocks...")
            fake.handlers["getinfo"] = warm
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.state, "starting")
            self.assertFalse(s.mining_ready)

    def test_auth_error(self):
        with FakeNode() as fake:
            s = fetch_node_status(RpcClient(fake.url, USER, "bad", timeout=2), now=NOW)
            self.assertEqual(s.state, "auth_error")

    def test_offline(self):
        s = fetch_node_status(RpcClient("http://127.0.0.1:1/", USER, PASSWORD, timeout=1), now=NOW)
        self.assertEqual(s.state, "offline")
        self.assertFalse(s.mining_ready)

    def test_optional_failures_are_degraded_not_fatal(self):
        with FakeNode() as fake:
            synced_node(fake)
            del fake.handlers["getmininginfo"]
            s = fetch_node_status(client(fake), now=NOW)
            self.assertEqual(s.state, "synced")
            self.assertIn("getmininginfo", s.degraded)
            self.assertIsNone(s.network_hashps)

    def test_to_dict_is_json_serialisable(self):
        import json
        with FakeNode() as fake:
            synced_node(fake)
            json.dumps(fetch_node_status(client(fake), now=NOW).to_dict())


if __name__ == "__main__":
    unittest.main()
