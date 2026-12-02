"""Verify process-local TLS on a real, isolated YonCode ACP worker."""

import json
from pathlib import Path
from queue import Queue
import subprocess
import sys
import tempfile
from threading import Thread
from urllib.request import urlopen
from uuid import uuid4

from yoncode_acp import default_cli
from yongpt_bridge import MODEL, MODEL_ID, managed_env, proxy, proxy_providers, trust_options


def verify_worker(work, root, port, trust):
    env = managed_env(root / "worker-config.json", proxy_providers(port))
    with (root / "worker.stderr").open("wb") as stderr:
        worker = subprocess.Popen(
            [default_cli(), *trust_options(trust), "acp", "worker", "--permission-mode=PLAN",
             f"--model={MODEL}"],
            cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=stderr,
            encoding="utf-8",
        )
        queue = Queue()

        def receive():
            for line in worker.stdout:
                queue.put(json.loads(line))
            queue.put(None)

        Thread(target=receive, daemon=True).start()
        events = []

        def request(request_id, method, params):
            message = {"jsonrpc": "2.0", "id": request_id, "method": method, "params": params}
            worker.stdin.write(json.dumps(message) + "\n")
            worker.stdin.flush()
            while True:
                response = queue.get(timeout=60)
                if response is None:
                    raise RuntimeError(f"Worker exited before replying to {method}")
                if response.get("id") == request_id and "method" not in response:
                    if "error" in response:
                        raise RuntimeError(f"{method}: {response['error']['message']}")
                    return response["result"]
                events.append(response)

        try:
            session_id = str(uuid4())
            session = request(1, "worker/session_new", {
                "sessionId": session_id, "cwd": str(work), "mcpServers": [],
            })
            result = request(2, "worker/session_prompt", {
                "sessionId": session.get("sessionId", session_id),
                "prompt": [{"type": "text", "text": "Call acp_status once and report the block count."}],
            })
            if result.get("stopReason") != "end_turn" or "[acp-status]" not in json.dumps(events):
                raise RuntimeError("Worker did not return a Billion Context status receipt")
        finally:
            worker.stdin.close()
            try:
                worker.wait(timeout=8)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()

    with urlopen(f"http://127.0.0.1:{port}/__bili/stats", timeout=5) as response:
        sessions = json.load(response)["sessions"]
    if not any(row["lastModel"] == MODEL_ID and row["requests"] > 0 for row in sessions):
        raise RuntimeError("Proxy did not observe a real Yongpt model request")
    return sum(row["requests"] for row in sessions)


def main():
    with tempfile.TemporaryDirectory(prefix="yoncode-worker-tls-") as directory:
        root = Path(directory)
        work = root / "workspace"
        work.mkdir()
        store = root / "sessions"
        store.mkdir()
        with proxy(root, store) as (port, trust, health):
            requests = verify_worker(work, root, port, trust)
            print(json.dumps({"worker_tls": "verified", "provider": "yongpt",
                              "model": MODEL_ID, "bili": health["version"], "requests": requests}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
