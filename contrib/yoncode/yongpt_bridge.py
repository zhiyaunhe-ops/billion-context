"""Start the workspace-scoped proxy without modifying desktop configuration."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

MODEL_HOST = "c1.yonyoucloud.com"
MODEL_ID = "deepseek/deepseek-flash"
MODEL = f"yongpt/{MODEL_ID}"
INSTALLED_BILI = Path.home() / ".dsh/profiles/desktop/node_modules/billion-context/dist/index.js"
FORK_DIST = Path(__file__).resolve().parents[2] / "dist" / "index.js"


def managed_env(config, providers=None):
    config.write_text(json.dumps({
        "version": 2,
        **{f"model.{tier}": MODEL for tier in ("default", "pro", "mini")},
        "providers": providers or {},
    }), encoding="utf-8")
    return dict(os.environ, YONCODE_CONFIG=str(config), YONCODE_DISABLE_AUTO_MEMORY="1",
                YONCODE_DISABLE_BACKGROUND_TASKS="1")


def proxy_providers(port):
    return {"yongpt": {
        "proxy": {"type": "http", "host": "127.0.0.1", "port": port},
    }}


def trust_options(trust):
    return (f"-Djavax.net.ssl.trustStore={trust}", "-Djavax.net.ssl.trustStorePassword=changeit")


def _node_permission_flags(root, store):
    flags = ["--permission"]
    probe = subprocess.run(
        ["node", "--permission", "--allow-net", "-e", ""],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if probe.returncode == 0:
        flags.append("--allow-net")
    flags.extend([
        "--allow-fs-read=*",
        f"--allow-fs-write={root}",
        f"--allow-fs-write={store}",
        "--allow-child-process",
    ])
    return flags


def _find_keytool():
    override = os.environ.get("YONCODE_KEYTOOL")
    if override and Path(override).is_file():
        return Path(override)
    found = shutil.which("keytool")
    if found:
        return Path(found)
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidate = Path(java_home) / "bin" / "keytool.exe"
        if candidate.is_file():
            return candidate
    local_app = os.environ.get("LOCALAPPDATA")
    if local_app:
        devkit = Path(local_app) / "Programs" / "YonCode-IDE" / "devkit"
        if devkit.is_dir():
            for candidate in sorted(devkit.glob("jdk*/bin/keytool.exe"), reverse=True):
                if candidate.is_file():
                    return candidate
    raise RuntimeError("A JDK keytool is required to create the process-local trust store")


@contextmanager
def proxy(root, store):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    config = root / "bili.json"
    config.write_text(json.dumps({
        "mitm": {"enabled": True, "domains": [MODEL_HOST]},
        "compress": {"modelContextLimit": 1_000_000},
    }), encoding="utf-8")
    bili = Path(os.environ.get("YONCODE_BILI_ENTRY", FORK_DIST if FORK_DIST.is_file() else INSTALLED_BILI))
    if not bili.is_file():
        raise RuntimeError(f"Billion Context entry not found: {bili}")
    env = {k: v for k, v in os.environ.items()
           if not k.startswith(("BILI_", "ACP_", "BILLION_CONTEXT_"))}
    for part in ("DATA", "STATE", "CONFIG", "CACHE"):
        env[f"XDG_{part}_HOME"] = str(root / part.lower())
    for name in ("TEMP", "TMP", "TMPDIR"):
        env[name] = str(root)
    env["BILI_SESSIONS_DIR"] = str(store)
    log_path = root / "bili.log"
    with log_path.open("wb") as log:
        child = subprocess.Popen([
            "node", *_node_permission_flags(root, store),
            str(bili.resolve()), "start", "--host", "127.0.0.1", "--port", str(port),
            "-c", str(config), "--no-auto-update",
        ], cwd=root, env=env, stdout=log, stderr=subprocess.STDOUT)
        ready = False
        try:
            for _ in range(50):
                if child.poll() is not None:
                    tail = log_path.read_text(encoding="utf-8", errors="replace")[-1600:]
                    raise RuntimeError(f"Billion Context exited before becoming ready:\n{tail}")
                try:
                    with urlopen(f"http://127.0.0.1:{port}/__bili/health", timeout=1) as response:
                        health = json.load(response)
                    ready = True
                    break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            else:
                raise RuntimeError("Billion Context loopback health check timed out")
            ca = root / "data/billion-context/ca/root-ca.pem"
            if not ca.is_file():
                raise RuntimeError("Billion Context did not create its temporary root CA")
            keytool = _find_keytool()
            trust = root / "cacerts"
            shutil.copyfile(keytool.parent.parent / "lib/security/cacerts", trust)
            subprocess.run([
                str(keytool), "-importcert", "-noprompt", "-alias", "bili-yongpt-lab",
                "-file", str(ca), "-keystore", str(trust), "-storepass", "changeit",
            ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
            yield port, trust, health
        finally:
            if child.poll() is None:
                try:
                    if ready:
                        with urlopen(Request(
                            f"http://127.0.0.1:{port}/__bili/shutdown", method="POST",
                        ), timeout=4):
                            pass
                        child.wait(timeout=15)
                        if child.returncode != 0:
                            raise RuntimeError(f"Billion Context shutdown exited {child.returncode}")
                    else:
                        child.terminate()
                        child.wait(timeout=10)
                except (URLError, TimeoutError, subprocess.TimeoutExpired) as exc:
                    child.kill()
                    child.wait(timeout=10)
                    raise RuntimeError(f"Could not confirm that the archive was flushed: {store}") from exc
