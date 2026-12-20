#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["websockets>=13", "httpx>=0.27"]
# ///
"""Phone simulator for the Pi TV hub (E03-S06).

  wsclient.py [--host 127.0.0.1:8765] pair [--name NAME]   # code typed in the terminal; token saved to tmp/wsclient.json
  wsclient.py key down | play <url> [auto|now|queue|browser|app] | volume step 5 | nav home | cmd <name> '<json args>'
  wsclient.py watch                                        # print events
  wsclient.py pointer-test --hz 120 --seconds 10           # synthetic pointer stream
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import sys
import time
from pathlib import Path

import httpx
from websockets.asyncio.client import connect

STORE = Path(__file__).resolve().parent.parent / "tmp" / "wsclient.json"


def load() -> dict:
    return json.loads(STORE.read_text()) if STORE.exists() else {}


def save(data: dict) -> None:
    STORE.parent.mkdir(parents=True, exist_ok=True)
    STORE.write_text(json.dumps(data, indent=2))
    STORE.chmod(0o600)


def pair(host: str, name: str) -> str:
    base = f"http://{host}"
    r = httpx.post(f"{base}/api/v1/pair/start", json={"device_name": name, "platform": "other"}, timeout=10)
    r.raise_for_status()
    pid = r.json()["pairing_id"]
    code = input("Pairing code shown on the TV (or in the hub terminal): ").strip()
    r = httpx.post(f"{base}/api/v1/pair/confirm", json={"pairing_id": pid, "code": code}, timeout=10)
    if r.status_code != 200:
        sys.exit(f"pairing failed: {r.text}")
    data = load()
    data[host] = {"token": r.json()["token"], "device_id": r.json()["device_id"]}
    save(data)
    print(f"paired as {r.json()['device_id']}; token saved to {STORE}")
    return r.json()["token"]


def token_for(host: str, name: str) -> str:
    entry = load().get(host)
    return entry["token"] if entry else pair(host, name)


async def run_cmd(host: str, token: str, cmd: str, args: dict) -> int:
    async with connect(f"ws://{host}/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}) as ws:
        await ws.recv()  # hello
        await ws.send(json.dumps({"t": "cmd", "id": 1, "cmd": cmd, "args": args}))
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), 20))
            if msg.get("t") == "ack" and msg["id"] == 1:
                print(json.dumps(msg, indent=2, ensure_ascii=False))
                return 0 if msg["ok"] else 1


async def watch(host: str, token: str) -> None:
    async with connect(f"ws://{host}/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}) as ws:
        async def pinger() -> None:
            while True:
                await asyncio.sleep(5)
                await ws.send(json.dumps({"t": "ping", "ts": int(time.time() * 1000)}))
        task = asyncio.create_task(pinger())
        try:
            async for raw in ws:
                msg = json.loads(raw)
                if msg.get("t") != "pong":
                    print(json.dumps(msg, ensure_ascii=False))
        finally:
            task.cancel()


async def pointer_test(host: str, token: str, hz: int, seconds: int) -> None:
    sent = 0
    async with connect(f"ws://{host}/api/v1/ws", additional_headers={"Authorization": f"Bearer {token}"}) as ws:
        await ws.recv()
        t0 = time.monotonic()
        next_t = t0
        while (now := time.monotonic()) - t0 < seconds:
            phase = (now - t0) * 2 * math.pi
            await ws.send(json.dumps({"t": "m", "dx": round(5 * math.cos(phase), 2), "dy": round(5 * math.sin(phase), 2)}))
            sent += 1
            next_t += 1 / hz
            await asyncio.sleep(max(0, next_t - time.monotonic()))
        t1 = time.monotonic()
        await ws.send(json.dumps({"t": "ping", "ts": 1}))
        await ws.recv()
    print(f"sent {sent} pointer messages in {t1 - t0:.1f}s ({sent / (t1 - t0):.0f}/s). Hub latency summary: tools/pi-logs.sh --since 2m | grep summary")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--host", default="127.0.0.1:8765")
    ap.add_argument("--name", default="wsclient")
    ap.add_argument("op", help="pair | watch | pointer-test | cmd | key | play | text | nav | volume | playback | launch | action")
    ap.add_argument("rest", nargs="*")
    ap.add_argument("--hz", type=int, default=120)
    ap.add_argument("--seconds", type=int, default=10)
    a = ap.parse_args()

    if a.op == "pair":
        pair(a.host, a.name)
        return
    tok = token_for(a.host, a.name)
    r = a.rest
    if a.op == "watch":
        asyncio.run(watch(a.host, tok))
    elif a.op == "pointer-test":
        asyncio.run(pointer_test(a.host, tok, a.hz, a.seconds))
    else:
        if a.op == "cmd":
            cmd, args = r[0], json.loads(r[1]) if len(r) > 1 else {}
        elif a.op == "key":
            cmd, args = "key", {"combo": r[0]} if "+" in r[0] else {"key": r[0]}
        elif a.op == "play":
            cmd, args = "play", {"url": r[0], **({"mode": r[1]} if len(r) > 1 else {}), "source": "wsclient"}
        elif a.op == "text":
            cmd, args = "text", {"text": r[0]}
        elif a.op == "nav":
            cmd, args = "nav", {"to": r[0]}
        elif a.op == "launch":
            cmd, args = "launch", {"app": r[0]}
        elif a.op == "action":
            cmd, args = "action", {"id": r[0], "confirm": "--confirm" in r}
        else:  # volume / playback: <op> [value]
            val = None
            if len(r) > 1:
                try:
                    val = float(r[1]) if "." in r[1] else int(r[1])
                except ValueError:
                    val = r[1]
            cmd, args = a.op, {"op": r[0], **({"value": val} if val is not None else {})}
        sys.exit(asyncio.run(run_cmd(a.host, tok, cmd, args)))


if __name__ == "__main__":
    main()
