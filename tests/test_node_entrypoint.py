"""Testet emark-node/entrypoint.sh im Trockenlauf (DEM_DRYRUN=1), ohne Core."""
import hashlib
import hmac
import os
import re
import stat
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPT = os.path.join(ROOT, "emark-node", "entrypoint.sh")
HEALTH = os.path.join(ROOT, "emark-node", "healthcheck.sh")


def read(path):
    with open(path) as fh:
        return fh.read()


def run(env_extra, data, secrets):
    env = {"PATH": os.environ["PATH"], "DEM_DRYRUN": "1", "DATA_DIR": data, "SECRETS_DIR": secrets}
    env.update(env_extra)
    return subprocess.run(["sh", SCRIPT], env=env, capture_output=True, text=True)


class AllowListTest(unittest.TestCase):
    def test_single_and_multiple_networks(self):
        with tempfile.TemporaryDirectory() as d:
            r = run({"RPC_ALLOW_IP": "10.21.0.0/16"}, os.path.join(d, "d"), os.path.join(d, "s"))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("-rpcallowip=10.21.*", r.stdout)
            self.assertNotIn("172.16", r.stdout)
            self.assertNotIn("rpcallowip=10.21.0.0", r.stdout)
            r = run({"RPC_ALLOW_IP": "10.21.0.0/16,192.168.5.0/24"}, os.path.join(d, "d2"), os.path.join(d, "s2"))
            self.assertEqual(r.stdout.count("-rpcallowip="), 2)
            self.assertIn("-rpcallowip=192.168.5.*", r.stdout)


class EntrypointTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = os.path.join(self.tmp.name, "data")
        self.sec = os.path.join(self.tmp.name, "secrets")

    def tearDown(self):
        self.tmp.cleanup()

    def creds(self):
        out = {}
        for line in read(os.path.join(self.sec, "node-rpc.env")).splitlines():
            k, _, v = line.strip().partition("=")
            out[k] = v
        return out

    def test_syntax_ok(self):
        for s in (SCRIPT, HEALTH):
            r = subprocess.run(["dash", "-n", s], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_dryrun_args_mainnet(self):
        r = run({}, self.data, self.sec)
        self.assertEqual(r.returncode, 0, r.stderr)
        line = r.stdout.strip()
        self.assertIn("-rpcport=4444", line)
        self.assertNotIn("-rpcbind", line)                    # die alte Node kennt es nicht
        # Die alte Node kennt kein CIDR bei -rpcallowip, nur Platzhalter
        for net in ["172.%d.*" % i for i in range(16, 32)] + ["192.168.*", "10.*"]:
            self.assertIn(f"-rpcallowip={net}", line)
        self.assertNotIn("0.0/", line)
        self.assertIn("-dbcache=100", line)
        self.assertIn("-rpcthreads=8", line)
        self.assertNotIn("-rpcworkqueue", line)
        self.assertNotIn("-nominting", line)  # Peercoin-Schalter
        self.assertNotIn("-avalanche", line)  # eCash-Schalter, eMark Core kennt ihn nicht
        self.assertNotIn("-testnet", line)
        self.assertNotIn("-regtest", line)
        self.assertNotIn("-prune", line)

    def test_conf_has_user_and_password_of_the_secret_file(self):
        run({}, self.data, self.sec)
        c = self.creds()
        conf = read(os.path.join(self.data, "eMark.conf"))
        self.assertIn(f"rpcuser={c['RPC_USER']}\n", conf)
        self.assertIn(f"rpcpassword={c['RPC_PASSWORD']}\n", conf)       # die alte Node kennt kein rpcauth
        self.assertNotIn("rpcauth", conf)
        self.assertIn("staking=0", conf)
        self.assertNotIn("disablewallet", conf)                         # getblocktemplate braucht die Wallet
        self.assertEqual(c["RPC_PORT"], "4444")

    def test_password_not_in_stdout(self):
        r = run({}, self.data, self.sec)
        pw = self.creds()["RPC_PASSWORD"]
        self.assertEqual(len(pw), 64)
        self.assertNotIn(pw, r.stdout + r.stderr)

    def test_file_permissions_are_private(self):
        run({}, self.data, self.sec)
        for p in (os.path.join(self.sec, "node-rpc.env"), os.path.join(self.data, "eMark.conf")):
            mode = stat.S_IMODE(os.stat(p).st_mode)
            self.assertEqual(mode, 0o600, f"{p}: {oct(mode)}")

    def test_password_is_stable_across_restarts(self):
        run({}, self.data, self.sec)
        pw1 = self.creds()["RPC_PASSWORD"]
        conf1 = read(os.path.join(self.data, "eMark.conf"))
        run({}, self.data, self.sec)
        self.assertEqual(self.creds()["RPC_PASSWORD"], pw1)
        self.assertEqual(read(os.path.join(self.data, "eMark.conf")), conf1)

    def test_networks(self):
        self.assertIn("-testnet", run({"DEM_NETWORK": "test"}, self.data, self.sec).stdout)
        self.assertNotEqual(run({"DEM_NETWORK": "regtest"}, self.data, self.sec).returncode, 0)   # Regtest der Node ist unbrauchbar
        self.assertNotIn("-prune", run({"PRUNE_MB": "2000"}, self.data, self.sec).stdout)           # die Node kennt kein Prune

    def test_invalid_input_rejected(self):
        bad = [
            {"DEM_NETWORK": "signet"},
            {"DBCACHE_MB": "abc"},
            {"MAX_CONNECTIONS": "-1"},
            {"RPC_ALLOW_IP": "0.0.0.0/0\nrpcallowip=1.1.1.1"},
            {"RPC_ALLOW_IP": "10.0.0.0/8,evil"},
            {"RPC_ALLOW_IP": "10.0.0.0/8 -evil"},
        ]
        for env in bad:
            r = run(env, self.data, self.sec)
            self.assertNotEqual(r.returncode, 0, env)
            self.assertNotIn("DRYRUN", r.stdout, env)


class HealthcheckTest(unittest.TestCase):
    def check(self, cli_body, extra_env=None):
        with tempfile.TemporaryDirectory() as d:
            cli = os.path.join(d, "fakecli")
            with open(cli, "w") as fh:
                fh.write("#!/bin/sh\n" + cli_body)
            os.chmod(cli, 0o755)
            env = {"PATH": os.environ["PATH"], "DATA_DIR": os.path.join(d, "data"), "DEM_BIN": cli}
            env.update(extra_env or {})
            return subprocess.run(["sh", HEALTH], env=env, capture_output=True).returncode

    def test_ok(self):
        self.assertEqual(self.check('echo "{}"; exit 0\n'), 0)

    def test_warmup_counts_as_healthy(self):
        self.assertEqual(self.check('echo "error code: -28"; echo "Loading block index..."; exit 1\n'), 0)

    def test_other_error_is_unhealthy(self):
        self.assertEqual(self.check('echo "error: Could not connect to the server"; exit 1\n'), 1)

    def test_uses_datadir_cookie_and_no_password(self):
        """Der Aufruf bekommt Datenordner, conf und Port, aber nie ein Passwort oder einen Benutzer auf der Kommandozeile."""
        body = ('case "$*" in *-rpcpassword*|*-rpcuser*|*stdin*) echo LEAK; exit 1;; esac\n'
                'case "$*" in *-datadir=*) ;; *) exit 1;; esac\n'
                'case "$*" in *-rpcport=4444*) ;; *) exit 1;; esac\n'
                'case "$*" in *getblockcount*) exit 0;; esac\nexit 1\n')
        self.assertEqual(self.check(body), 0)

    def test_network_flag(self):
        self.assertEqual(self.check('case "$*" in *-testnet*) exit 0;; esac\nexit 1\n', {"DEM_NETWORK": "test"}), 0)


if __name__ == "__main__":
    unittest.main()


class AddnodeTest(unittest.TestCase):
    def test_no_addnodes_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            r = run({}, os.path.join(d, "d"), os.path.join(d, "s"))
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertNotIn("addnode", read(os.path.join(d, "d", "eMark.conf")))

    def test_addnodes_can_be_set(self):
        with tempfile.TemporaryDirectory() as d:
            run({"ADDNODES": "1.2.3.4,5.6.7.8"}, os.path.join(d, "d"), os.path.join(d, "s"))
            conf = read(os.path.join(d, "d", "eMark.conf"))
            self.assertIn("addnode=1.2.3.4:4555", conf)
            self.assertIn("addnode=5.6.7.8:4555", conf)

    def test_bad_addnodes_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            r = run({"ADDNODES": "1.2.3.4;rm"}, os.path.join(d, "d"), os.path.join(d, "s"))
            self.assertNotEqual(r.returncode, 0)
