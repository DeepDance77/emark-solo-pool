"""Fake-JSON-RPC-Server fuer Tests.

Das ist KEINE echte eMark-Node. Die Antwortformen (HTTP 500 bei RPC-Fehlern, 401 bei falschem Login, 404 bei unbekannter
Methode) sind die der Bitcoin-0.8-Familie. Die Feldnamen der Antworten folgen dem Quellcode der eMark-Node v2.1.1.0
(src/rpcmisc.cpp, rpcmining.cpp, rpcblockchain.cpp); an einer laufenden Node werden sie vom CI-Regtest geprueft.
"""
import base64
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

USER, PASSWORD = "dempool", "s3cret-test-password"


class FakeNode:
    def __init__(self):
        self.handlers = {}  # method -> callable(params) -> result | raises FakeRpcError
        self.calls = []
        self.lock = threading.Lock()
        node = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                length = int(self.headers.get("Content-Length", 0))
                req = json.loads(self.rfile.read(length))
                expected = "Basic " + base64.b64encode(f"{USER}:{PASSWORD}".encode()).decode()
                if self.headers.get("Authorization") != expected:
                    self.send_response(401)
                    self.end_headers()
                    return
                with node.lock:
                    node.calls.append((req["method"], req["params"]))
                fn = node.handlers.get(req["method"])
                if fn is None:
                    body, status = {"result": None, "error": {"code": -32601, "message": "Method not found"}, "id": req["id"]}, 404
                else:
                    try:
                        body, status = {"result": fn(req["params"]), "error": None, "id": req["id"]}, 200
                    except FakeRpcError as e:
                        body, status = {"result": None, "error": {"code": e.code, "message": e.message}, "id": req["id"]}, 500
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                try:
                    self.wfile.write(data)
                except (BrokenPipeError, ConnectionResetError):
                    pass  # Client hat (z. B. wegen Timeout) schon aufgelegt

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *a):
        self.server.shutdown()
        self.server.server_close()


class FakeRpcError(Exception):
    def __init__(self, code, message):
        self.code, self.message = code, message


GENESIS = {"main": "000000bc0ddf15573115c44b81d8b10e9ebd868b5c967f408bda273656f30e28",
           "test": "0000752b9e9142c3ec3d9e84f86feb59ce9e7e44d64996b5a021dbf55e3b4355",
           "regtest": "00139c39e6641a864a384ba4f6b351e98498e7e3ee7463433e8440ad307450f2"}


def synced_node(fake, *, chain="main", blocks=1000, peers=8, tip_time=1_000_000):
    """Antworten der eMark-Node (alter Stil): getinfo statt getblockchaininfo, kein Header-Zaehler, kein IBD-Flag."""
    best = "ab" * 32
    fake.handlers["getinfo"] = lambda p: {
        "version": "v2.1.1.0", "protocolversion": 60018, "blocks": blocks, "timeoffset": 0, "connections": peers,
        "proxy": "", "ip": "1.2.3.4", "difficulty": {"proof-of-work": 12.5, "proof-of-stake": 0.5},
        "testnet": chain == "test", "errors": "",
    }
    fake.handlers["getblockhash"] = lambda p: GENESIS[chain] if p == [0] else best
    fake.handlers["getbestblockhash"] = lambda p: best
    fake.handlers["getblock"] = lambda p: {"hash": best, "confirmations": 1, "height": blocks, "time": tip_time}
    fake.handlers["getmininginfo"] = lambda p: {
        "blocks": blocks, "difficulty": {"proof-of-work": 12.5}, "blockvalue": 12_500_000, "netmhashps": 1.5e6,
        "pooledtx": 3, "testnet": chain == "test", "errors": "",
    }
