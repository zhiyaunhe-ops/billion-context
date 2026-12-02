# YonCode: resume a folded conversation

This opt-in Windows launcher uses [Billion Context](https://github.com/ranxianglei/billion-context)
and [acp-kernel](https://github.com/ranxianglei/acp-kernel) with YonCode's existing Yongpt login.
It uses a separate CLI process and proxy configuration; desktop defaults are unaffected.

```powershell
python .\contrib\yoncode\yoncode.py 'D:\work\project'
# Type /exit to close the launcher. Pick up the same chat later:
python .\contrib\yoncode\yoncode.py 'D:\work\project' --resume latest
```

Use `--resume <YonCode session ID>` for an older chat. The launcher prints the ID at startup.
Omit `--resume` to start a new chat with a separate archive. Once resumed, ask YonCode to
use `search_context` and `decompress` to find and recover a specific old result.

Each archive is stored under `%LOCALAPPDATA%\billion-context\yoncode-sessions` and is bound to
one YonCode session in one workspace. It includes original text from folded messages, so treat
it like your YonCode transcript. Use this launcher to resume; opening the same chat in the stock
desktop does not connect its archive. The launcher does not retroactively recover blocks from
older ephemeral proxy runs.

Requirements: YonCode CLI with active Yongpt login, Python 3.10+, Node.js 26, and JDK `keytool`.
Use the fork's built `dist/index.js` or the already installed Billion Context v0.1.218 from
DSH Desktop. Set `YONCODE_BILI_ENTRY` only if your compatible entry is elsewhere.
Run `python .\contrib\yoncode\verify_resume.py` to test folding, exit/restart, exact recovery,
and session isolation with synthetic data and real Yongpt requests.

## 中文：退出后继续聊

这条 Windows 启动命令复用 YonCode 的 Yongpt 登录，不改变桌面默认配置：

```powershell
python .\contrib\yoncode\yoncode.py 'D:\work\project'
# 输入 /exit 退出。重新打开最新的同工作区会话：
python .\contrib\yoncode\yoncode.py 'D:\work\project' --resume latest
```

启动时会打印 YonCode 会话 ID。要打开更早的会话，指定 `--resume <会话 ID>`；
不带 `--resume` 会新开会话并隔离档案。续聊后可让模型先用 `search_context`
定位区块，再用 `decompress` 找回原文。

档案在本机的 `%LOCALAPPDATA%\billion-context\yoncode-sessions`，含已折叠消息的原文，
请和 YonCode 会话历史一样保管。请用本启动器续聊；桌面直接打开旧会话不会连接这个档案，
以前随临时代理退出而丢失的档案也无法补回。

需要已登录的 YonCode CLI、Python 3.10+、Node.js 26 和 JDK 的 `keytool`。
启动器使用本分支构建的 `dist/index.js` 或 DSH Desktop 已安装的 Billion Context v0.1.218；
其他安装路径可用 `YONCODE_BILI_ENTRY` 指定。用 `python .\contrib\yoncode\verify_resume.py`
可复验退出续聊、原文恢复和会话隔离；它使用合成数据和真实 Yongpt。
