"""Run an external USI mate engine; never interpret its output as a ply bound."""

import argparse
import json
import queue
import subprocess
import sys
import threading
import time


def run(engine, sfen, moves, ms):
    if not sfen.strip() or any(x in sfen for x in "\r\n") or any(
            not m or any(c.isspace() for c in m) for m in moves):
        return {"status": "UNKNOWN", "reason": "invalid_input"}
    lines = queue.Queue()
    try:
        child = subprocess.Popen(engine, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                                 errors="replace")
    except OSError:
        return {"status": "UNKNOWN", "reason": "engine_unavailable"}
    def reader():
        try:
            for line in child.stdout:
                lines.put(line.strip())
        finally:
            lines.put(None)
    thread = threading.Thread(target=reader, daemon=True)
    thread.start()
    end = time.monotonic() + ms / 1000 + 5
    def send(s):
        child.stdin.write(s + "\n")
        child.stdin.flush()
    def wait(pred):
        while True:
            remaining = end - time.monotonic()
            if remaining <= 0:
                raise queue.Empty
            line = lines.get(timeout=remaining)
            if line is None:
                raise EOFError
            if pred(line):
                return line
    try:
        send("usi")
        wait(lambda s: s == "usiok")
        send("isready")
        wait(lambda s: s == "readyok")
        send("position sfen " + sfen + (" moves " + " ".join(moves) if moves else ""))
        send(f"go mate {ms}")
        reply = wait(lambda s: s == "checkmate" or s.startswith("checkmate "))
        fields = reply.split()[1:]
        if fields in (["timeout"], ["notimplemented"], ["none"], []):
            return {"status": "UNKNOWN", "reason": fields[0] if fields else "empty"}
        if fields == ["nomate"]:
            return {"status": "ENGINE_REPORT", "result": "nomate", "independent_proof": False}
        return {"status": "ENGINE_REPORT", "result": "moves", "moves": fields, "independent_proof": False}
    except (EOFError, OSError, queue.Empty):
        return {"status": "UNKNOWN", "reason": "transport_or_deadline"}
    finally:
        try:
            send("quit")
            child.wait(timeout=.3)
        except (OSError, subprocess.TimeoutExpired):
            child.kill()
            child.wait()
        thread.join(timeout=.5)
        child.stdin.close()
        child.stdout.close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--engine", required=True, help="Path to an external executable")
    p.add_argument("--sfen", required=True)
    p.add_argument("--move", action="append", default=[], help="Append in actual history order")
    p.add_argument("--ms", type=int, default=1000)
    a = p.parse_args()
    if not 1 <= a.ms <= 180000:
        p.error("--ms must be within [1, 180000]")
    result = run([a.engine], a.sfen, a.move, a.ms)
    print(json.dumps(result))
    return int(result["status"] == "UNKNOWN")


if __name__ == "__main__":
    sys.exit(main())
