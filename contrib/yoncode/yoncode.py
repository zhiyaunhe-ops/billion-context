"""Start or resume a YonCode workspace with its own Billion Context archive."""

import argparse
from contextlib import contextmanager
import json
import msvcrt
import os
from pathlib import Path
import sys
import tempfile
from uuid import UUID, uuid4

from yoncode_acp import Agent, ask_permission, default_cli
from yongpt_bridge import MODEL, managed_env, proxy, proxy_providers, trust_options


def archive_home():
    return Path(os.environ["LOCALAPPDATA"]) / "billion-context" / "yoncode-sessions"


def session_uuid(raw):
    return str(UUID(raw))


def select_archive(home, workspace, resume):
    if resume is None:
        archive = home / str(uuid4())
        archive.mkdir(parents=True)
        return archive, None

    requested = None if resume == "latest" else session_uuid(resume)
    matches = []
    for binding in home.glob("*/session.json"):
        info = json.loads(binding.read_text(encoding="utf-8"))
        session = info["yoncode_session"]
        if Path(info["workspace"]) != workspace:
            if requested == session:
                raise RuntimeError(f"Session {session} is already bound to {info['workspace']}")
            continue
        if requested is None or requested == session:
            matches.append((binding.stat().st_mtime_ns, binding.parent, session))
    if matches:
        _, archive, session = max(matches)
        return archive, session
    if requested is None:
        raise RuntimeError(f"No saved Billion Context archive in {workspace}; use an explicit YonCode session ID")
    # A desktop session has a YonCode transcript but no archive yet. Use a
    # deterministic directory so concurrent first attaches share the lock.
    archive = home / requested
    archive.mkdir(parents=True, exist_ok=True)
    return archive, requested


@contextmanager
def own_archive(archive):
    with (archive / "active.lock").open("a+b") as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise RuntimeError("This YonCode session is already open in another launcher") from exc
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)


class WorkspaceSession:
    def __init__(self, agent, workspace, archive, port, existing):
        self.agent = agent
        self.workspace = workspace
        self.archive = archive
        self.port = port
        self.request("initialize", {"protocolVersion": 1, "clientCapabilities": {}})
        params = {"cwd": str(workspace), "mcpServers": []}
        if existing:
            # The CLI restores its own transcript. Retaining every replayed
            # chunk here would keep a second copy until the next prompt.
            self.request("session/load", {**params, "sessionId": existing}, retain_updates=False)
            self.id = existing
            if not (self.archive / "session.json").is_file():
                self.save_binding()
        else:
            self.id = session_uuid(self.request("session/new", params)["sessionId"])

    def request(self, method, params, **kwargs):
        reply = self.agent.request(method, params, **kwargs)
        if "error" in reply:
            raise RuntimeError(reply["error"]["message"])
        return reply["result"]

    def turn(self, prompt, **kwargs):
        result = self.request("session/prompt", {
            "sessionId": self.id, "prompt": [{"type": "text", "text": prompt}],
        }, **kwargs)
        self.save_binding()
        return result

    def save_binding(self):
        # Publish only after the host loads an existing session or accepts a turn.
        temporary = self.archive / "session.tmp"
        temporary.write_text(json.dumps({
            "yoncode_session": self.id, "workspace": str(self.workspace),
        }), encoding="utf-8")
        temporary.replace(self.archive / "session.json")


@contextmanager
def open_workspace(workspace, *, resume=None, home=None, permission="ASK"):
    archive, existing = select_archive(home if home is not None else archive_home(), workspace, resume)
    with own_archive(archive), tempfile.TemporaryDirectory(prefix="yoncode-bili-workspace-") as directory:
        store = archive / "store"
        store.mkdir(exist_ok=True)
        root = Path(directory)
        with proxy(root, store) as (port, trust, _):
            agent = Agent(
                default_cli(), root, workspace, managed_env(root / "yoncode.json", proxy_providers(port)),
                ask=ask_permission, permission=permission, options=(f"--model={MODEL}",),
                jvm_options=trust_options(trust),
            )
            try:
                yield WorkspaceSession(agent, workspace, archive, port, existing)
            finally:
                agent.close()


def show(update):
    change = update.get("sessionUpdate")
    if change == "agent_message_chunk":
        print(update.get("content", {}).get("text", ""), end="", flush=True)
    elif change == "tool_call":
        print(f"\n[{update.get('title', 'tool')}]", flush=True)


def console(session):
    print(f"YonCode session: {session.id}", flush=True)
    print(f"Context dashboard: http://127.0.0.1:{session.port}/__bili/", flush=True)
    print("/exit saves the session archive. Reopen with --resume latest or the session ID.", flush=True)
    while True:
        try:
            prompt = input("\nyoncode> ").strip()
        except EOFError:
            return
        if prompt == "/exit":
            return
        if prompt:
            try:
                session.turn(prompt, on_update=show)
                print(flush=True)
            except RuntimeError as exc:
                print(f"YonCode: {exc}", file=sys.stderr, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workspace", type=Path, help="Existing workspace directory")
    parser.add_argument("--resume", metavar="latest|SESSION_ID",
                        help="Resume the latest archive, or load a YonCode session by ID")
    args = parser.parse_args()
    workspace = args.workspace.resolve(strict=True)
    if not workspace.is_dir():
        parser.error(f"Workspace must be a directory: {workspace}")
    try:
        with open_workspace(workspace, resume=args.resume) as session:
            console(session)
    except KeyboardInterrupt:
        return 130
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"YonCode: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")
    raise SystemExit(main())
