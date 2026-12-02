"""Opt-in live regression: fold, restart, search, and recover fixture data."""

import json
from pathlib import Path
import tempfile
from urllib.request import urlopen

from yoncode import open_workspace, select_archive


def status(session):
    with urlopen(f"http://127.0.0.1:{session.port}/__bili/stats", timeout=5) as response:
        return json.load(response)["sessions"]


def turn(session, prompt, phrase):
    result = session.turn(prompt)
    answer = "".join(
        update.get("content", {}).get("text", "")
        for event in session.agent.events
        for update in [event.get("params", {}).get("update", {})]
        if update.get("sessionUpdate") == "agent_message_chunk"
    )
    if result.get("stopReason") != "end_turn" or phrase not in answer:
        raise AssertionError(ascii(answer))
    return answer


def main():
    with tempfile.TemporaryDirectory(prefix="yoncode-bili-resume-check-") as directory:
        root = Path(directory)
        home = root / "archives"
        workspace = root / "workspace"
        workspace.mkdir()
        source = workspace / "audit.txt"
        original = "ZX-4927 | cents=381775 | code=KQ6NTH3"
        source.write_text("\n".join(
            original if i == 79 else f"ZX-{2000 + i} | cents={i * 137 + 187} | note=synthetic invoice"
            for i in range(125)
        ) + "\n", encoding="utf-8")
        first_prompt = f"Use Read on the complete synthetic file {source}; return only the first invoice ID."
        with open_workspace(workspace, home=home, permission="PLAN") as session:
            session_id = session.id
            archive = session.archive
            turn(session, first_prompt, "ZX-2000")
            turn(session, "Call acp_status; give the exact refs for the completed audit.txt Read "
                          "call and result. Do not read or fold anything.", "[acp-status]")
            turn(session, "Use compress only on that completed Read pair. Include the unique phrase "
                          "ORCHID_CONTEXT_468 in the summary, but no individual invoice values. "
                          "Give the successful block ID.", "b1")
            first, = status(session)
            assert first["blocks"] == 1, first["blocks"]
            print("Folded one block; closing launcher and proxy.", flush=True)

        assert select_archive(home, workspace, "latest") == (archive, session_id)
        with open_workspace(workspace, home=home, resume=session_id, permission="PLAN") as resumed:
            assert resumed.id == session_id and resumed.archive == archive
            turn(resumed, "Call search_context for ORCHID_CONTEXT_468 and report the matching block. "
                          "Do not Read or decompress now.", "Found 1 block(s)")
            turn(resumed, "Call decompress on block b1 with full=true and without toFile. "
                          "Return the exact amount and code for ZX-4927 in the form "
                          "ZX-4927 | cents=NUMBER | code=CODE. Do not re-read audit.txt.", original)
            continued, = status(resumed)
            assert continued["id"] == first["id"], (first["id"], continued["id"])
            assert continued["wholeBlockRestores"] > first["wholeBlockRestores"]
            print("Resumed the same session; searched b1 and recovered the exact amount and code.", flush=True)

        with open_workspace(workspace, home=home, permission="PLAN") as other:
            assert other.id != session_id and other.archive != archive
            turn(other, first_prompt, "ZX-2000")
            clean, = status(other)
            assert clean["blocks"] == 0
            print("A new session in the same workspace cannot see archived blocks.", flush=True)


if __name__ == "__main__":
    main()
