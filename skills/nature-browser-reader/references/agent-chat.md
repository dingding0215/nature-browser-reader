# 边读边问

## 在读者电脑上启动

先用当前版本重新生成旧 HTML。在 Skill 目录运行下列命令，将文件路径替换为实际路径。默认地址是 `http://127.0.0.1:8765/`，以终端输出为准。端口冲突可加 `--port 8770`。保持终端运行。

```sh
python scripts/serve_reader.py --reader "reader.html"
```

服务会列出找到的 Codex CLI 和 Claude Code，以及已配置的模型。用右栏「边读边问」选择。可用 `--default local` 等参数指定初始选项。没有对应账号时不会自动转发到其他模型。直接双击 HTML 仍可离线阅读，在线问答需要本机服务。云端 Agent 或 Cowork 如无法持续监听读者电脑的端口，可先交付 HTML，再在读者电脑上启动此服务。

## 划线翻译

在正文选中文字或点已经保存的高亮，点「翻译」。第一次选择模型和中英方向后再发送。本页后续划线翻译沿用该模型，根据选文自动判断方向，可随时改选、重译、停止和复制。只发送所选文字与翻译方向，不附文献标题、聊天记录、笔记或文件，不写进聊天历史。每次最多 6000 个字符。离线打开网页时可查看已有整段对照，未预译的句子需要本机服务。

可独立推荐轻量翻译模型。下例需要当前账号支持所填的型号和强度，实际按用户确认的选择替换。启动参数只设置本次服务的首选项，保留其他已配置入口，不改变问答或全局默认值。

```sh
python scripts/serve_reader.py --reader reader.html --translation-provider codex --translation-model gpt-6-luna --translation-effort low
python scripts/serve_reader.py --reader reader.html --translation-provider claude-code --translation-model sonnet --translation-effort low
```

API 或本地模型使用下表环境变量与 `--translation-provider`，CLI 的型号和档位参数仅适用于 Codex 或 Claude Code。若服务没有配置模型，仍可用[文献库](library.md)。
## 模型接入

- **Codex**（`codex`）需要登录 Codex CLI，运行 `codex login status` 检查。支持 `--codex` 指定可执行文件。
- **Claude Code**（`claude-code`）需要在本机登录，使用支持 `--safe-mode`、流式 JSON 输入输出的近期命令行版本。支持 `--claude` 指定可执行文件。仅安装 Claude 桌面端或给它上传 Skill 不会建立这个连接。
- **模型 API** 按下表在启动服务的终端配置环境变量。模型编号按账号可用列表填写。密钥保存在服务端环境中，不进入 HTML。API 使用量按相应服务计费。
- **本地模型** 先在 Ollama、LM Studio 等服务中加载模型，开启兼容 OpenAI Chat Completions 的接口。地址只允许本机回环。选择本地端点时也请核实它实际运行的模型和数据去向。

| 选项 | 模型编号变量 | 凭据 |
| --- | --- | --- |
| Claude API（claude） | `READER_ANTHROPIC_MODEL` | `ANTHROPIC_API_KEY` |
| Gemini（gemini） | `READER_GEMINI_MODEL` | `GEMINI_API_KEY` |
| DeepSeek（deepseek） | `READER_DEEPSEEK_MODEL` | `DEEPSEEK_API_KEY` |
| OpenAI（openai） | `READER_OPENAI_MODEL` | `OPENAI_API_KEY` |
| 本地（local） | `READER_LOCAL_MODEL` | 可选 `READER_LOCAL_KEY` |

PowerShell 示例，模型名换成本机实际加载的名称。Ollama 默认使用下方地址，LM Studio 常用 `http://127.0.0.1:1234/v1`。macOS 和 Linux 用 `export 变量名=值`。改动配置后重启服务并刷新。每类 API 显示一个配置好的模型。

```powershell
$env:READER_LOCAL_MODEL = "本机模型名"
$env:READER_LOCAL_BASE = "http://127.0.0.1:11434/v1"
python scripts/serve_reader.py --reader "reader.html" --default local
```

图片需要模型支持视觉输入。DeepSeek 默认只发送文字，确认所选型号和接口都支持图片后可设 `READER_DEEPSEEK_VISION=1`。其他 API 和本地模型默认允许提交图片。若模型只读文本，将对应的模型变量末尾 `_MODEL` 改为 `_VISION` 作为另一个变量名，值设为 `0`，如 `READER_LOCAL_VISION=0`。纯文本模式会拦住带图问题，用户可以换模型或移除图片。CLI 的看图能力取决于实际登录和模型。

## 带上引文、图片和文件

1. 选中一段原文点「提问」，或直接打开「边读边问」。点击「添加附件」、拖入文件，或在输入框粘贴截图。可以把原文、截图和另一篇论文一起比较。
2. 展开预览，检查将发送的图片或删改文字。支持 PNG、JPEG、WebP，图片转成最长边不超过 2400 像素的 JPEG。DOCX 读取正文和表格文字。也支持 TXT、Markdown、CSV、TSV、TeX、JSON、LOG、PY、BibTeX、RIS。
3. PDF 需要在运行服务的 Python 环境安装 `python -m pip install "pymupdf>=1.24"`。默认只读文字，按 PDF 文件页序选页，例如 `2,4-6`。扫描件、公式或图表可勾选「按图片读」再点「读取」。重新读取会重置该文件的预览编辑。每份 PDF 一次最多提取 200 页文字或 6 页图像。无文字页会提示。
4. 每次最多 6 个文件，每个原文件最多 16 MiB。发送内容合计最多 6 万个字符和 6 张图片，处理后的图片合计最多 12 MiB。单份长文预览会标出截取，模型上下文较小时可进一步缩短。
5. 发送时会附上题名、问题、当前引文、仍在列表中的附件和该模型最近四轮已完成问答的文字（每段回答最多保留前 2500 字）。附件在后续提问中会重复发送，包括切换模型后仍留在列表中的附件。移除后不再附带原文件内容，先前回答仍可能提及它。需要彻底隔开上下文时先点「清空对话」。
6. 文件预览在本机处理。问答服务不建附件库，Codex 图片临时文件随本次请求清理。发送后，所选服务或 CLI 可能按自己的规则记录或保留数据。清空本页不会删除服务商记录。分享前确认有权发送材料。不要把密钥填进聊天框。

页面仅在当前会话保留聊天。笔记和收藏按浏览器存储范围区分，换地址前分别备份。写作拆解和相似文献可以预填问题，发送前可编辑。相关文献检索会联系 OpenAlex。公式和字体已内置，回答结束后自动排版。选中公式提问时会附上原始 LaTeX。
