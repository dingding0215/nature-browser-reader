# 启动 Agent 问答

先用 `render_reader.py` 生成带聊天面板的 HTML，然后确认 `codex login status` 显示已登录。未登录时可运行 `codex login`。本机 Codex CLI 通过 App Server 流式回答。

```sh
python scripts/serve_reader.py --reader "<browser-reader.html>"
```

脚本路径相对本 Skill。打开终端打印的本地地址，默认是 `http://127.0.0.1:8765/`。端口已占用时可传 `--port`，CLI 未加入 PATH 时可传 `--codex` 指定可执行文件。给用户打开或链接生成的本地地址。

在正文中选中一个段落内的文字，点浮层里的「问 Agent」。已有高亮的菜单也可提问。右栏会显示引文和段落编号，点编号可回到原文。聊天框可以移除引文、附上当前段、继续追问或停止回复。发送前用户能看到要附上的引文。发送时，Codex 收到题名、问题、引文和最近四轮已完成的问答。聊天记录保留在当前页面会话中。

文件版仍可离线阅读。本地 Agent 服务只提供选中的阅读器页面，只监听回环地址。Agent 版公式显示 LaTeX 源码，笔记按该本地地址保存。想沿用文件版笔记时，可在旧页导出 JSON，再用 Agent 版的笔记面板导入。

写作拆解面板的“让 Agent 拆解”会附上整节原文（超过 2400 字时截断并提示）和固定的拆解提问；相关文献的“让 Agent 类比”会把候选文献的题名和摘要放进问题、附上本文首段。两者都只是预填问题，发送前可修改。Agent 版也能联网检索 OpenAlex（页面的 CSP 只额外放行 `https://api.openalex.org`）。
