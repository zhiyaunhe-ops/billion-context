# YonCode: resume a folded conversation

This opt-in Windows launcher uses [Billion Context](https://github.com/ranxianglei/billion-context)
and [acp-kernel](https://github.com/ranxianglei/acp-kernel) with YonCode's existing Yongpt login.
It uses a separate CLI process and proxy configuration; desktop defaults are unaffected.

```powershell
python .\contrib\yoncode\yoncode.py 'D:\work\project'
# Type /exit to close the launcher. Pick up the same chat later:
python .\contrib\yoncode\yoncode.py 'D:\work\project' --resume latest
```

To pick up an existing desktop chat, wait for its current turn to finish, then run the launcher
with the chat's original workspace and `--resume <YonCode session ID>`. It loads the existing
transcript and starts a new fold archive if there isn't one yet. Use only one client to continue
the chat. `--resume latest` selects among chats already linked to an archive; omit `--resume`
to start a separate chat. To find and recover a folded result, ask the model to use
`search_context` and `decompress`.

The YonCode proxy passes `--gc-memory-reducer-start-delay-ms=2000` to Node. This lets V8
start reclaiming idle heap sooner between turns. It does not cap peak memory or guarantee
that memory is returned after two seconds. Compare private commit at the same idle interval
after equivalent requests. To check the launch arguments, run
`python -m unittest test_proxy_runtime` from `contrib/yoncode`.

Each archive is stored under `%LOCALAPPDATA%\billion-context\yoncode-sessions` and is bound to
one YonCode session in one workspace. It includes original text from folded messages, so treat
it like your YonCode transcript. Use this launcher to resume; opening the same chat in the stock
desktop does not connect its archive. The launcher does not retroactively recover blocks from
older ephemeral proxy runs.

Requirements: YonCode CLI with active Yongpt login, Python 3.10+, Node.js with
the permission model, and JDK `keytool`. The launcher uses Node on PATH or
the Windows YonCode IDE devkit, and checks support for `--allow-net` before
launch. It looks for keytool in `YONCODE_KEYTOOL`, PATH, JAVA_HOME, then the
IDE devkit. Tested with Node 22.23.4 and 26.13.1.
Use the fork's built `dist/index.js` or the already installed Billion Context v0.1.218 from
DSH Desktop. Set `YONCODE_BILI_ENTRY` only if your compatible entry is elsewhere.
Run `python .\contrib\yoncode\verify_resume.py` to test attaching an unproxied chat, folding,
exit/restart, exact recovery, and session isolation with synthetic data and real Yongpt requests.

### Desktop worker TLS experiment

Run `python .\contrib\yoncode\probe_backend_worker.py` to verify the TLS path with a real,
isolated Yongpt request. YonCode `6.0.0-202609.release.31` completes the request and returns
`acp_status` when the trust store is passed directly to `acp worker`. The desktop worker
pool does not inherit the parent process's trust-store arguments and rejects the proxy
certificate. The probe does not enable desktop-wide compression or change Kanban retries.

## 中文：退出后继续聊

这条 Windows 启动命令复用 YonCode 的 Yongpt 登录，不改变桌面默认配置：

```powershell
python .\contrib\yoncode\yoncode.py 'D:\work\project'
# 输入 /exit 退出。重新打开最新的同工作区会话：
python .\contrib\yoncode\yoncode.py 'D:\work\project' --resume latest
```

要接上已有的桌面对话，等桌面当前轮结束，用**原工作区路径**和
`--resume <YonCode 会话 ID>` 启动。它会加载原会话；如果还没有折叠档案，就从接入时
开始保存。不要在桌面和启动器里同时继续同一条对话。`--resume latest` 只在已经绑定档案
的会话里选最新一条；不带 `--resume` 会新开会话。之后可以让模型先用
`search_context` 定位区块，再用 `decompress` 找回原文。

档案在本机的 `%LOCALAPPDATA%\billion-context\yoncode-sessions`，含已折叠消息的原文，
请和 YonCode 会话历史一样保管。请用本启动器续聊；桌面直接打开旧会话不会连接这个档案，
以前随临时代理退出而丢失的档案也无法补回。

需要已登录的 YonCode CLI、Python 3.10+、支持权限模式的 Node.js 和 JDK 的 `keytool`。
启动器先找 PATH 中的 Node，找不到再用 Windows 上 YonCode IDE 自带的版本。它会检查该版本
是否接受 `--allow-net`。已验证 Node 22.23.4 和 26.13.1。`keytool` 的查找顺序是
`YONCODE_KEYTOOL`、PATH、JAVA_HOME、IDE 自带 JDK。
启动器使用本分支构建的 `dist/index.js` 或 DSH Desktop 已安装的 Billion Context v0.1.218；
其他安装路径可用 `YONCODE_BILI_ENTRY` 指定。用 `python .\contrib\yoncode\verify_resume.py`
可复验接入旧会话、退出续聊、原文恢复和会话隔离；它使用合成数据和真实 Yongpt。

### 桌面 worker 证书验证

运行 `python .\contrib\yoncode\probe_backend_worker.py` 可用真实 Yongpt 模型复验。
在 YonCode `6.0.0-202609.release.31` 上，把独立信任库直接传给 `acp worker`，
可以收到 `acp_status` 返回。桌面的 worker 池不继承父进程的证书参数，仍会拒绝
代理证书。这个脚本只启动隔离 worker，不开启桌面默认压缩，也不改 Kanban 自动重试。
