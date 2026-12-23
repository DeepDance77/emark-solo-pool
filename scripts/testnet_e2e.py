#!/usr/bin/env python3
"""Ende-zu-Ende-Pruefung der Blockfindung gegen einen ECHTEN eMark-Daemon (eMarkd) im Testnet (Live-Pruefung).

Der Regtest der eMark-Node ist fuer das Mining unbrauchbar (fest eingebaute Mainnet-Pruefpunkte bei Block 111/171), deshalb
wird `-testnet` verwendet (niedrige Difficulty, Reife 10 Bloecke).

Ablauf:
  1. Startet den Pool-Prozess (echte Datenbank, echter Stratum-Server) gegen die angegebene Node.
  2. Fehlerfaelle mit dem Testminer: veraenderte Coinbase/Merkle-Wurzel, falsche Nonce, unbekannter Job usw. Danach muss die
     Blockhoehe der Node UNVERAENDERT sein.
  3. Der Testminer (eigener Code) findet N Bloecke und reicht sie ein.
  4. Fuer jeden Block fragt das Skript die ECHTE Node (`getblock <hash> true`): Block in der Kette? Nonce, nBits, Merkle-Wurzel,
     Zeit gleich dem Header des Testminers? Genau eine Coinbase-Ausgabe an die konfigurierte Adresse, Betrag == Subvention (+ Gebuehren)?
     Coinbase-Zeit == Blockzeit? Hoehe +1?
  Ergebnis: Tabelle OK/FEHLER und Rueckgabewert 0 nur, wenn alles stimmt.

Benutzung (zwei Nodes im Testnet, die miteinander verbunden sind; getblocktemplate verlangt mindestens einen Peer, siehe docs/LIVE-CHECKS.md):
    python scripts/testnet_e2e.py --rpc-url http://127.0.0.1:PORT/ --rpc-user u --rpc-password p --blocks 3
Selbsttest der Pruefung gegen die simulierte Node (zeigt NICHT, dass die echte Node die Bloecke annimmt):
    python scripts/testnet_e2e.py --selftest
Sicherheit: Es wird ausschliesslich mit einer frisch erzeugten Adresse gearbeitet, deren Schluessel niemand besitzt (Testcoins gehen
verloren, im Testnet ohne Bedeutung). Nie gegen Mainnet starten: das Skript bricht ab, wenn die Genesis nicht die des Testnets ist."""
import argparse
import asyncio
from decimal import Decimal
import json
import logging
import os
import struct
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in ("common", "backend", "stratum", "tests"):
    sys.path.insert(0, os.path.join(ROOT, p))

from app.db import Database                                   # noqa: E402
from app.runtime import PoolRuntime                           # noqa: E402
from app.settings import SettingsStore                        # noqa: E402
from demcommon.rpc import RpcClient                           # noqa: E402
from dempool import testminer as tm                           # noqa: E402
from dempool.address import decode_address, encode_address   # noqa: E402

TESTNET_GENESIS = "0000752b9e9142c3ec3d9e84f86feb59ce9e7e44d64996b5a021dbf55e3b4355"   # aus src/main.cpp (Testnet, bits 1f00ffff)
GENESIS_WAIT_SECONDS = 240      # Peers und Ende des Initial Block Download dauern (gemessen am Quelltext: ca. 15 s nach dem letzten Blockwechsel)


def fresh_testnet_address() -> str:
    """P2PKH-Adresse (Testnet, Versionsbyte 111) mit zufaelligem Hash160: niemand besitzt den Schluessel. Nur fuer das Testnet."""
    return encode_address("p2pkh", os.urandom(20), "test")


class Report:
    def __init__(self):
        self.rows: list[tuple[bool, str, str]] = []

    def add(self, ok: bool, name: str, detail: str = "") -> bool:
        self.rows.append((ok, name, detail))
        print(f"{'OK     ' if ok else 'FEHLER '}{name}" + (f"  [{detail}]" if detail else ""), flush=True)
        return ok

    @property
    def ok(self) -> bool:
        return bool(self.rows) and all(r[0] for r in self.rows)


def verify_block(rpc: RpcClient, rec: dict, address: str, expected_height: int, rep: Report, expected_reward: int | None = None) -> None:
    h = rec["hash"]
    hdr = bytes.fromhex(rec["header"])
    version, prev, merkle, ntime, bits, nonce = struct.unpack("<i32s32sIII", hdr)
    try:
        info = rpc.call("getblock", [h, True])
    except Exception as exc:                                          # noqa: BLE001
        rep.add(False, f"Block {h[:16]}…: Node kennt den Block nicht", str(exc)[:120])
        return
    rep.add(info.get("hash") == h, f"Block {h[:16]}…: Hash laut Node == selbst berechneter Hash")
    rep.add(info.get("height") == expected_height, f"Block {h[:16]}…: Hoehe {expected_height}", f"Node: {info.get('height')}")
    rep.add(int(info.get("nonce", -1)) == nonce, f"Block {h[:16]}…: Nonce stimmt")
    rep.add(str(info.get("bits", "")).lower() == f"{bits:08x}", f"Block {h[:16]}…: nBits stimmt", str(info.get("bits")))
    rep.add(info.get("merkleroot") == merkle[::-1].hex(), f"Block {h[:16]}…: Merkle-Wurzel stimmt")
    rep.add(int(info.get("time", -1)) == ntime, f"Block {h[:16]}…: Zeit stimmt")
    rep.add(int(info.get("confirmations", 0)) >= 1, f"Block {h[:16]}…: in der Hauptkette", f"Bestaetigungen: {info.get('confirmations')}")
    try:
        cb = info["tx"][0]
        vout = cb["vout"]
        rep.add(len(vout) == 1, f"Block {h[:16]}…: Coinbase hat genau eine Ausgabe", f"{len(vout)} Ausgaben")
        addrs = vout[0]["scriptPubKey"].get("addresses", [])
        rep.add(addrs == [address], f"Block {h[:16]}…: Coinbase zahlt an die konfigurierte Adresse", f"Node: {addrs}")
        rep.add(int(cb.get("time", -1)) == ntime, f"Block {h[:16]}…: Coinbase-Zeit == Blockzeit", f"Coinbase: {cb.get('time')}")
        paid = int((Decimal(str(vout[0]["value"])) * 1_000_000).to_integral_value())
        if expected_reward is not None:
            rep.add(paid == expected_reward, f"Block {h[:16]}…: Betrag == coinbasevalue der Vorlage", f"{paid} == {expected_reward}")
    except Exception as exc:                                          # noqa: BLE001
        rep.add(False, f"Block {h[:16]}…: Coinbase-Auszahlung nicht pruefbar", str(exc)[:120])


async def run(rpc: RpcClient, blocks: int, workdir: str, rpc_for_verify: RpcClient, selftest_hooks=None) -> Report:
    rep = Report()
    logging.getLogger("dempool").setLevel(logging.WARNING)
    try:
        genesis = rpc.call("getblockhash", [0])
    except Exception as exc:                                          # noqa: BLE001
        rep.add(False, "Node erreichbar", str(exc)[:200])
        return rep
    if not rep.add(genesis == TESTNET_GENESIS, "Node laeuft im Testnet", f"Genesis={genesis}"):
        return rep
    with Database(os.path.join(workdir, "pool.db")) as db:
        SettingsStore(db).update({"network": "test"})
    rt = PoolRuntime(workdir, rpc, listen_host="127.0.0.1", stratum_port_override=0,
                     intervals={"node_poll": 1.0, "poll_status": 0.5, "save_miners": 5, "sink_flush": 0.1, "publish": 5, "prune": 3600, "backup": 3600})
    await rt.start()
    try:
        addr = fresh_testnet_address()
        res = rt.service.set_payout({"address": addr, "confirm": True}, "testnet-e2e")
        if asyncio.iscoroutine(res):
            await res
        for _ in range(int(GENESIS_WAIT_SECONDS * 10)):
            if rt.manager.current is not None:
                break
            await asyncio.sleep(0.1)
        ok_tpl = rt.manager.current is not None
        detail = ""
        if not ok_tpl:
            st = rt.manager.status()
            detail = f"last_error={st.get('last_error')} not_ready={st.get('not_ready_reason')}"
            try:   # Zustand der Node zur Diagnose (keine Zugangsdaten)
                gi = rpc.call("getinfo")
                detail += f" | blocks={gi.get('blocks')} connections={gi.get('connections')} errors={gi.get('errors')}"
            except Exception as exc:                                  # noqa: BLE001
                detail += f" | getinfo nicht lesbar: {str(exc)[:200]}"
        if not rep.add(ok_tpl, "Pool hat eine gueltige Blockvorlage von der echten Node", detail):
            return rep
        port, user = rt.server.port, f"{addr}.e2e"
        tpl_value = rt.manager.current.coinbase_value
        height0 = rpc_for_verify.call("getblockcount")
        for name in ("tampered-merkle", "tampered-coinbase", "bad-nonce", "unknown-job", "bad-extranonce2", "unauthorized"):
            o = await tm.run_scenario("127.0.0.1", port, user, name, timeout=20)
            rep.add(o.passed, f"Fehlerfall {name}", o.observed)
        rep.add(rpc_for_verify.call("getblockcount") == height0, "Nach den Fehlerfaellen ist die Blockhoehe unveraendert", f"{height0}")
        found = await tm.mine_forever("127.0.0.1", port, user, blocks=blocks, timeout=20, log=lambda s: print("   ", s, flush=True))
        for i, rec in enumerate(found, 1):
            rep.add(rec["accepted"], f"Testminer-Treffer {i}: vom Pool angenommen")
            verify_block(rpc_for_verify, rec, addr, height0 + i, rep)
        if found:
            best = rpc_for_verify.call("getbestblockhash")
            rep.add(best == found[-1]["hash"], "Letzter Block ist die Spitze der Node-Kette")
        rep.add(len(found) == blocks, f"{blocks} Bloecke gefunden", f"gefunden: {len(found)}")
        await asyncio.sleep(1.0)
        by = rt.service.blocks({})["summary"]["by_status"]
        rep.add(sum(v for k, v in by.items() if k in ("node_accepted", "network_confirmed", "mature")) == blocks,
                "Blockhistorie des Pools: alle Bloecke von der Node akzeptiert", str(by))
    finally:
        await rt.stop()
    return rep


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rpc-url")
    ap.add_argument("--rpc-user")
    ap.add_argument("--rpc-password")
    ap.add_argument("--blocks", type=int, default=3)
    ap.add_argument("--selftest", action="store_true", help="Pruefung gegen die simulierte Node (nur Selbsttest des Skripts)")
    a = ap.parse_args(argv)
    if a.selftest:
        return selftest(a.blocks)
    if not (a.rpc_url and a.rpc_user is not None and a.rpc_password is not None):
        ap.error("--rpc-url, --rpc-user und --rpc-password sind noetig (oder --selftest)")
    rpc = RpcClient(a.rpc_url, a.rpc_user, a.rpc_password, timeout=30)
    with tempfile.TemporaryDirectory() as d:
        rep = asyncio.run(run(rpc, a.blocks, d, rpc))
    print("\nERGEBNIS:", "ALLES IN ORDNUNG" if rep.ok else "FEHLER, siehe oben")
    return 0 if rep.ok else 1


def selftest(blocks: int) -> int:
    """Pruefung gegen die simulierte Node: derselbe Ablauf, die Node-Antworten werden aus den eingereichten Bloecken gebaut."""
    for p in ("tests",):
        sys.path.insert(0, os.path.join(ROOT, p))
    import hashlib
    from block_decoder import decode_block
    from fake_node import FakeNode, USER, PASSWORD, synced_node
    from gbt_fixture import gbt
    from test_template_manager import State, make_fake

    class RegState(State):
        def template(self):
            return gbt(height=self.height, prev=self.prev, txs=self.txs, bits="1f00ffff")

    dsha = lambda b: hashlib.sha256(hashlib.sha256(b).digest()).digest()     # noqa: E731
    chain: list[bytes] = []
    state = RegState()
    with FakeNode() as fake, tempfile.TemporaryDirectory() as d:
        synced_node(fake, chain="regtest", peers=3)
        fake.handlers["getblockhash"] = lambda p: TESTNET_GENESIS if p == [0] else "11" * 32     # der Selbsttest gibt sich als Testnet aus
        make_fake(fake, state)

        def submit(p):
            raw = bytes.fromhex(p[0])
            chain.append(raw)
            state.bump(height=state.height + 1, prev=dsha(raw[:80])[::-1].hex())
        fake.handlers["submitblock"] = submit
        fake.handlers["getblockcount"] = lambda p: 1000 + len(chain)
        fake.handlers["getbestblockhash"] = lambda p: dsha(chain[-1][:80])[::-1].hex() if chain else state.prev

        def getblock(p):
            from fake_node import FakeRpcError
            for i, raw in enumerate(chain):
                if dsha(raw[:80])[::-1].hex() == p[0]:
                    v, prev, merkle, t, bits, nonce = struct.unpack("<i32s32sIII", raw[:80])
                    out = {"hash": p[0], "height": 1001 + i, "confirmations": len(chain) - i, "nonce": nonce, "bits": f"{bits:08x}",
                           "merkleroot": merkle[::-1].hex(), "time": t}
                    if len(p) > 1 and p[1]:
                        from dempool.address import NETWORKS
                        cb = decode_block(raw)["vtx"][0]
                        cbtx = {"time": cb["time"], "vout": []}
                        for o in cb["vout"]:
                            hash160 = o["script"][3:23]
                            cbtx["vout"].append({"value": o["value"] / 1_000_000, "scriptPubKey": {
                                "addresses": [encode_address("p2pkh", hash160, "test")]}})
                        out["tx"] = [cbtx]
                    return out
            raise FakeRpcError(-5, "Block not found")
        fake.handlers["getblock"] = getblock
        fake.handlers["validateaddress"] = lambda p: {"isvalid": True, "address": p[0]}
        rpc = RpcClient(fake.url, USER, PASSWORD, timeout=10)
        rep = asyncio.run(run(rpc, blocks, d, rpc))
    print("\nSELBSTTEST:", "bestanden (simulierte Node, kein Beweis fuer die echte Node)" if rep.ok else "FEHLER")
    return 0 if rep.ok else 1


if __name__ == "__main__":
    sys.exit(main())
