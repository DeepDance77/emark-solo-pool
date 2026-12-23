#!/usr/bin/env python3
"""Zeigt die ECHTE getblocktemplate-Antwort der laufenden eMark-Node und prueft, ob der Pool sie versteht.

Warum: Die Vorlagenform stammt aus dem gelesenen Quellcode (v2.1.1.0). Dieses Skript zeigt, was die Node wirklich liefert.
Es aendert nichts, reicht nichts ein und gibt keine Zugangsdaten aus.

Benutzung im Pool-Container (ohne Datei):
    docker exec -i <web-container> python - < scripts/gbt_dump.py
Oder gegen eine beliebige Node (z. B. im CI):
    python scripts/gbt_dump.py --rpc-url http://127.0.0.1:19001/ --rpc-user u --rpc-password p
"""
import argparse
import json
import os
import sys

try:
    ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for _p in ("common", "stratum"):
        sys.path.insert(0, os.path.join(ROOT, _p))
except NameError:
    pass

from demcommon.rpc import RpcClient, RpcError                            # noqa: E402
from dempool.template import TemplateError, parse_template               # noqa: E402


def creds(path="/secrets/node-rpc.env"):
    vals = {}
    with open(path, encoding="utf-8") as fh:
        for ln in fh:
            if "=" in ln:
                k, v = ln.strip().split("=", 1)
                vals[k] = v
    return vals["RPC_USER"], vals["RPC_PASSWORD"], int(vals.get("RPC_PORT", "4444"))


def shorten(obj, depth=0):
    """Kuerzt lange Hex-Texte und die Transaktionsliste, damit die Ausgabe lesbar bleibt."""
    if isinstance(obj, dict):
        return {k: (f"<{len(v)} Transaktionen>" if k == "transactions" and isinstance(v, list) else shorten(v, depth + 1))
                for k, v in obj.items()}
    if isinstance(obj, list):
        return [shorten(v, depth + 1) for v in obj]
    if isinstance(obj, str) and len(obj) > 90:
        return obj[:40] + "..." + obj[-10:]
    return obj


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--rpc-url")
    ap.add_argument("--rpc-user")
    ap.add_argument("--rpc-password")
    a = ap.parse_args(argv)
    if a.rpc_url:
        url, user, password = a.rpc_url, a.rpc_user or "", a.rpc_password or ""
    else:
        user, password, port = creds()
        url = f"http://{os.environ.get('NODE_HOST', 'node')}:{port}/"
    rpc = RpcClient(url, user, password, timeout=60)
    try:
        info = rpc.call("getinfo")
        print("Node:", info.get("version"), "| Verbindungen:", info.get("connections"), "| Hoehe:", info.get("blocks"),
              "| Testnet-Flag:", info.get("testnet"))
    except RpcError as exc:
        print("FEHLER bei der Node-Abfrage:", exc)
        return 1
    try:
        raw = rpc.call("getblocktemplate", [])
    except RpcError as exc:
        print("FEHLER getblocktemplate:", exc.code, exc.message)
        return 1
    print("\n=== Antwort der Node (gekuerzt) ===")
    print(json.dumps(shorten(raw), indent=2, sort_keys=True))
    print("\n=== Versteht der Pool diese Antwort? ===")
    try:
        t = parse_template(raw)
    except TemplateError as exc:
        print("NEIN:", exc)
        return 1
    print("JA. Hoehe", t.height, "| bits", t.bits_hex, "| Transaktionen", len(t.transactions), "| coinbasevalue", t.coinbase_value)
    print(" Anteil fuer die Auszahladresse:", t.miner_value, "| Warnungen:", list(t.warnings) or "keine")
    return 0


if __name__ == "__main__":
    sys.exit(main())
