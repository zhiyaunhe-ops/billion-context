"""Minimal YonCode ACP client for the standalone workspace launcher."""

import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread


class Agent:
    def __init__(self, cli, root, work, env, *, ask=None, timeout=None,
                 permission="ASK", options=(), jvm_options=()):
        self.events = []
        self.inbox = Queue()
        self.request_id = 0
        self.ask = ask
        self.timeout = timeout
        self.log = (root / "cli.stderr.log").open("wb")
        self.process = subprocess.Popen(
            [cli, *jvm_options, "acp", "serve", "--acp-single-process", f"--permission-mode={permission}",
             *options],
            cwd=work, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.log, encoding="utf-8",
        )
        Thread(target=self.collect, daemon=True).start()

    def collect(self):
        for line in self.process.stdout:
            try:
                self.inbox.put(json.loads(line))
            except ValueError:
                continue
        self.inbox.put(None)

    def send(self, value):
        self.process.stdin.write(json.dumps({"jsonrpc": "2.0", **value}) + "\n")
        self.process.stdin.flush()

    def request(self, method, params, *, on_update=None, retain_updates=True):
        self.request_id += 1
        self.events.clear()
        self.send({"id": self.request_id, "method": method, "params": params})
        while True:
            try:
                event = self.inbox.get(timeout=self.timeout)
            except Empty as exc:
                raise RuntimeError(f"Timeout awaiting {method}") from exc
            if event is None:
                raise RuntimeError(f"YonCode exited awaiting {method}: {self.process.poll()}")
            if event.get("id") == self.request_id and "method" not in event:
                return event
            if "method" in event and "id" in event:
                if event["method"] == "session/request_permission":
                    params = event["params"]
                    selected = self.ask(params) if self.ask else None
                    outcome = ({"outcome": "selected", "optionId": selected}
                               if selected else {"outcome": "cancelled"})
                    self.send({"id": event["id"], "result": {"outcome": outcome}})
                else:
                    self.send({"id": event["id"], "error": {"code": -32601, "message": "Unsupported"}})
            else:
                update = event.get("method") == "session/update"
                if retain_updates or not update:
                    self.events.append(event)
                if on_update and update:
                    on_update(event["params"]["update"])

    def close(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.log.close()


def default_cli():
    return str(Path(os.environ["LOCALAPPDATA"]) / "Programs" / "Yoncode" / "yoncode-cli.exe")


def ask_permission(params):
    options = params.get("options", [])
    print("Permission:", params.get("toolCall", {}).get("title", "Tool call"))
    for index, option in enumerate(options, 1):
        print(f"{index}. {option['name']}")
    answer = input("Choose an option, or Enter to cancel: ").strip()
    if answer.isdecimal() and 1 <= int(answer) <= len(options):
        return options[int(answer) - 1]["optionId"]
    return None
