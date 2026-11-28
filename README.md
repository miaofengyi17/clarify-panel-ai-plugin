<p align="center">
  <img src="assets/banner.png" alt="ClarifyPanel — 接在你的 AI 客户端上" width="100%">
</p>

<h1 align="center">ClarifyPanel</h1>

<p align="center">
  本地 OpenAI 兼容网关 + 桌面上下文面板。<br>
  <b>让当前 AI 在同一次回答里摊开理解、记忆和已完成事项，并主动提出 3 个可点击的澄清问题。</b>
</p>

<p align="center">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.10%2B-2DD4BF?style=flat-square&logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/Gateway-FastAPI-2DD4BF?style=flat-square">
  <img alt="Providers" src="https://img.shields.io/badge/Upstream%20Providers-15-2DD4BF?style=flat-square">
  <img alt="No browser" src="https://img.shields.io/badge/Browser-not%20required-2DD4BF?style=flat-square">
  <img alt="License" src="https://img.shields.io/badge/License-MIT-2DD4BF?style=flat-square">
</p>

---

## 产品简介

ClarifyPanel 是一个运行在本机的 AI 编程辅助工具。

它由两部分组成：

- **本地 OpenAI 兼容网关**：把 AI 客户端的请求转发给 DeepSeek、OpenAI、Claude、Gemini、Qwen、Kimi 等模型；
- **桌面悬浮面板**：显示当前模型对任务的理解、记住的上下文、已经完成的事、需要注意的知识和 3 个澄清问题。

你不需要更换聊天客户端，也不需要浏览器扩展。只要客户端支持自定义 OpenAI Base URL，就可以接入。

```text
Chatbox / Cherry Studio / Cline / Continue / Open WebUI / OpenAI SDK
                              │
                              ▼
                http://127.0.0.1:8765/v1
                              │
                              ▼
                    ClarifyPanel 本地网关
                     ├─ 注入隐藏协议
                     ├─ 转发给上游模型
                     ├─ 解析回答末尾的面板
                     └─ 推送到桌面悬浮窗
                              │
                              ▼
              DeepSeek / OpenAI / Claude / Gemini / Qwen / …
```

面板内容由**当前对话的模型**在同一次请求中生成，不另开一个模型，也不需要单独的 API Key。

---

## 产品展示

<p align="center">
  <img src="assets/desktop-main.png" width="380" alt="ClarifyPanel 上下文面板">
</p>

<p align="center">
  <sub>上下文面板：当前任务、理解、记忆、已完成、需要知道的知识、风险和纠偏入口</sub>
</p>

<p align="center">
  <img src="assets/desktop-questions.png" width="380" alt="ClarifyPanel 澄清问题">
</p>

<p align="center">
  <sub>自主澄清：点开问题查看猜测答案、推荐项，也可以直接输入</sub>
</p>

---

## 核心功能

### 上下文面板

- **模型当前的理解**：一句话说明它准备做什么；
- **记住的上下文**：用户约束、技术栈、已确认信息；
- **已经做了 / 已确认**：截至本轮的完成事项；
- **需要知道的知识**：边界、异常、实现坑点；
- **仍可能理解错**：模型自己承认的不确定点；
- **理解纠偏**：一句话告诉它哪里理解错了，下一轮修正。

### 自主澄清

- 模型基于当前任务提出 **3 个会影响实现的问题**；
- 每个问题提供 **2–4 个猜测答案**，并标注推荐项；
- 支持点选，也支持自由输入；
- 答案记录后进入下一轮对话，模型据此继续。

### 多模型路由

- 内置 15 个上游预设；
- 支持 OpenAI 兼容协议、Anthropic Messages、Gemini GenerateContent；
- 模型名自动路由，也可以用 `provider/model` 强制指定；
- 客户端已有 Key 可以透传，也可以在面板设置里单独配置。

### 本地优先

- 网关只监听 `127.0.0.1`；
- 不收集遥测；
- 不上传到自有服务器；
- 面板和配置都在本机。

---

## 支持与不支持

### 支持

| 项目 | 说明 |
|---|---|
| OpenAI 兼容客户端 | Chatbox、Cherry Studio、Cline、Continue、Open WebUI、任意 OpenAI SDK |
| 上游模型 | DeepSeek、OpenAI、Anthropic Claude、Google Gemini、Qwen、Kimi、GLM、SiliconFlow、OpenRouter、Groq、Mistral、xAI、Ollama、LM Studio、自定义 |
| 流式回答 | OpenAI 兼容上游逐 token；Claude/Gemini 原生适配为合成流 |
| 工具调用 | OpenAI 兼容上游透传；Cline 等工具型客户端请使用这类上游 |
| 多显示器 / 高 DPI | 桌面悬浮窗支持拖动、置顶、收起 |

### 不支持

| 项目 | 原因 |
|---|---|
| 官方 ChatGPT / DeepSeek 手机或桌面 App | 不提供自定义 Base URL 入口 |
| 完全封闭的 AI APP | 没有插件 API，也不允许改 API 地址 |
| 在客户端 UI 内显示面板 | 面板是桌面悬浮窗，不注入客户端界面 |
| Claude / Gemini 原生 tools | 当前原生适配器只支持文本 |
| 自动把回答发送给客户端 | 网关无法主动触发客户端请求；需要用户在客户端发一条“继续” |

> ClarifyPanel 是独立开源项目，与 DeepSeek、OpenAI、Anthropic、Google 等厂商无隶属关系。

---

## 工作方式

1. **客户端请求**：AI 客户端把请求发到 `http://127.0.0.1:8765/v1`；
2. **注入协议**：网关在 system 消息里加入 ClarifyPanel 协议；
3. **正常回答**：上游模型照常写代码、解释方案；
4. **附带面板**：模型在回答末尾输出一个隐藏的 `clarify-panel` JSON；
5. **解析剥离**：网关解析 JSON，并从客户端可见文本中删除；
6. **桌面展示**：面板显示理解、记忆、已完成、知识、风险、3 个问题；
7. **回答回传**：你记录回答后，在客户端发“继续”，网关把回答注入下一轮请求。

---

## 快速开始

### 环境要求

- Python **3.10+**
- Windows 10/11、macOS 12+ 或带桌面环境的 Linux
- 一个可用的上游 API Key，或本机 Ollama

### 安装

```bash
git clone https://github.com/miaofengyi17/clarify-panel.git
cd clarify-panel

python -m venv .venv
# Windows:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

python -m pip install -r requirements.txt
python -m clarify_panel
```

Windows 也可以双击 `start.bat`，或运行 `.\run.ps1`；macOS/Linux 可以运行 `./run.sh`。

<p align="center">
  <img src="assets/desktop-onboarding.png" width="330" alt="首次启动的接入引导">
</p>

<p align="center">
  <sub>首次启动：面板会显示本地网关地址和客户端接入步骤</sub>
</p>

只启动网关、不打开桌面面板：

```bash
python -m clarify_panel --headless
```

### 你会看到

- 桌面右上角悬浮窗；
- 本地网关地址：`http://127.0.0.1:8765/v1`；
- 首次使用显示客户端接入步骤；
- 设置里可以配置上游 API Key。

---

## 接入 AI 客户端

完整说明见 [`docs/CLIENTS.md`](docs/CLIENTS.md)。核心步骤：

### 1. 新建 OpenAI 兼容服务

在客户端里选择：

```text
OpenAI / OpenAI Compatible / 自定义 OpenAI
```

### 2. 填 Base URL

```text
http://127.0.0.1:8765/v1
```

写到 `/v1` 为止，不要写 `/v1/chat/completions`。

### 3. 填 Key 和模型

- **API Key**：你的上游 Key；
- **Model**：`deepseek-chat`、`gpt-4o`、`claude-sonnet-4-5`、`gemini-2.0-flash`、`qwen-plus` 等；
- 路由不确定时用 `provider/model`，例如 `deepseek/deepseek-chat`。

### 常见客户端

| 客户端 | 配置位置 |
|---|---|
| Chatbox | 设置 → 模型提供方 → 自定义/OpenAI 兼容 |
| Cherry Studio | 设置 → 模型服务 → OpenAI → API 地址 |
| Cline | 设置 → API Configuration → OpenAI Compatible |
| Continue | `~/.continue/config.yaml` 的 `apiBase` |
| Open WebUI | Admin Settings → Connections → OpenAI API |
| OpenAI SDK | `base_url="http://127.0.0.1:8765/v1"` |

### 官方 App 说明

官方 ChatGPT、DeepSeek 手机/桌面 App 不提供自定义 Base URL，无法接入。  
请使用上述支持 OpenAI 兼容接口的客户端；底层仍然可以调用 DeepSeek、OpenAI、Claude、Gemini 等模型。

---

## 支持的模型服务

| 服务 | 协议 | 默认 Base URL | 示例模型 |
|---|---|---|---|
| DeepSeek | OpenAI | `https://api.deepseek.com/v1` | `deepseek-chat` |
| OpenAI / ChatGPT API | OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| Anthropic Claude | Anthropic | `https://api.anthropic.com` | `claude-sonnet-4-5` |
| Google Gemini | Gemini | `https://generativelanguage.googleapis.com` | `gemini-2.0-flash` |
| 通义千问 | OpenAI | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| Kimi | OpenAI | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| 智谱 GLM | OpenAI | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| 硅基流动 | OpenAI | `https://api.siliconflow.cn/v1` | `deepseek-ai/DeepSeek-V3` |
| OpenRouter | OpenAI | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| Groq | OpenAI | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| Mistral | OpenAI | `https://api.mistral.ai/v1` | `mistral-large-latest` |
| xAI Grok | OpenAI | `https://api.x.ai/v1` | `grok-3-mini` |
| Ollama | OpenAI | `http://localhost:11434/v1` | `qwen2.5-coder:7b` |
| LM Studio | OpenAI | `http://localhost:1234/v1` | `local-model` |
| 自定义 | OpenAI | 自填 | 自填 |

详细配置、Key 优先级、错误码见 [`docs/PROVIDERS.md`](docs/PROVIDERS.md)。

---

## 使用流程

### 1. 提问

在 AI 客户端里正常提问：

```text
用 C++ 写一个五子棋程序
```

### 2. 查看面板

模型回答后，桌面悬浮窗显示：

- 当前任务和理解；
- 记住的上下文；
- 已经做了/已确认；
- 需要知道的知识；
- 仍可能理解错的风险；
- 3 个澄清问题。

### 3. 点开问题

问题默认折叠。点击后展开：

- **为什么问**：这个问题会改变什么实现；
- **2–4 个猜测答案**：可以一键点选；
- **自定义输入**：可以直接写自己的回答。

### 4. 记录回答

点 **记录回答**。

回答暂存在本地网关，不会立刻出现在客户端聊天记录里。

### 5. 到客户端发送“继续”

在 AI 客户端发送任意一条消息，例如：

```text
继续
```

网关会把上一轮面板中的回答附加到这条消息，模型因此看到你的选择。

### 6. 面板更新

模型继续写代码，并在下一轮回答末尾输出新的面板：

- `done` 增加已确认事项；
- `questions` 替换为新问题；
- 面板显示最新的理解。

### 7. 理解不对时

点 **理解有偏差？纠正它 →**，输入：

```text
我不是要 Qt，我要控制台版。
```

记录后同样在客户端发“继续”。

---

## 性能表现

在内部编程任务评测中，加入上下文面板与自主澄清后：

| 场景 | 完成率变化 | 平均交互轮次变化 |
|---|---:|---:|
| 确切需求 | 90.0% → **93.0%** | 5.53 → **5.17**（−6.3%） |
| 模糊需求 | 90.0% → **91.0%** | 7.32 → **6.57**（−10.3%） |

成功题平均轮次：

| 场景 | 之前 | 之后 | 变化 |
|---|---:|---:|---:|
| 确切需求 | 5.03 | **4.81** | −4.3% |
| 模糊需求 | 7.02 | **6.23** | −11.3% |

> 内部评测数据，实际效果会因模型、任务、客户端和使用方式而异，不构成效果保证。

---

## 设置

桌面面板右上角 `⚙` 打开设置：

| 设置项 | 说明 |
|---|---|
| 监听端口 | 默认 `8765`；保存后自动重启网关 |
| 默认上游 | 模型名无法匹配时使用 |
| 上游服务 | 逐个配置 Base URL、模型、API Key |
| 测试连接 | 用当前表单值发一条 `ping` |
| 悬浮窗置顶 | 保持在其他窗口上方 |
| 配置文件 | `~/.clarify_panel/config.json` |

### Key 优先级

1. 设置页里该上游的 Key；
2. 客户端请求头：`Authorization` / `x-api-key` / `x-goog-api-key`；
3. 首次启动时的环境变量。

### 模型路由

```text
deepseek-chat        → DeepSeek
gpt-4o               → OpenAI
claude-sonnet-4-5    → Anthropic
gemini-2.0-flash     → Gemini
openrouter/...       → OpenRouter
```

强制路由：

```text
deepseek/deepseek-chat
openai/gpt-4o
```

---

## 常见问题

### 这是浏览器插件吗？

不是。ClarifyPanel 是本地网关 + 桌面悬浮窗，不依赖浏览器。

### 官方 ChatGPT / DeepSeek App 能用吗？

不能。官方 App 不提供自定义 Base URL。请使用 Chatbox、Cherry Studio、Cline、Continue、Open WebUI 或 OpenAI SDK 等客户端。

### 需要为面板单独准备 API Key 吗？

不需要。面板使用的是当前对话模型；Key 仍然是你客户端/设置里的上游 Key。

### 为什么回答要再发一次“继续”？

网关无法主动让客户端发请求，只能在你下一次请求时注入回答。面板提供“复制‘继续’提示”。

### 客户端聊天记录里为什么没有我的回答？

回答被注入到请求上下文，不在客户端 UI 中显示。面板会保留，模型能看到。

### 支持工具调用吗？

OpenAI 兼容上游支持透传；Claude/Gemini 原生适配器暂不支持 tools。

### 能同时接多个客户端吗？

可以。所有客户端都指向同一个网关；面板显示最近一次请求的会话。不同对话用首条 user 消息区分。

### 数据会传到你们服务器吗？

不会。网关只在本机运行，请求直接发给你配置的上游模型服务商。

---

## 隐私与安全

- 网关默认只绑定 `127.0.0.1`；
- 不收集遥测；
- 不上传到本项目服务器；
- 对话只发送给你配置的上游模型；
- API Key 保存在 `~/.clarify_panel/config.json`，明文，仅本机；
- 协议和回答会进入上游模型上下文；
- 请遵守所使用 AI 客户端的服务条款。

---

## 项目结构

```text
clarify-panel/
├── clarify_panel/
│   ├── app.py              # 启动网关 + 桌面面板 + CLI
│   ├── config.py           # 15 个上游预设与配置
│   ├── protocol.py         # 协议、JSON 解析、流式剥离、注入
│   ├── router.py           # 模型名 → 上游路由
│   ├── gateway.py          # FastAPI 网关 / OpenAI / Anthropic / Gemini
│   ├── state.py            # 网关与 UI 共享状态
│   ├── server.py           # uvicorn 后台线程
│   └── ui/
│       ├── main_window.py
│       ├── settings_window.py
│       └── theme.py
├── docs/
│   ├── CLIENTS.md          # 客户端接入
│   ├── PROVIDERS.md        # 上游模型
│   ├── PROTOCOL.md         # 协议与流式剥离
│   ├── DESIGN.md
│   ├── TROUBLESHOOTING.md
│   └── PUBLISHING.md
├── tests/
├── tools/validate_panel.py
├── requirements.txt
├── pyproject.toml
└── README.md
```

---

## 开发

```bash
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m compileall -q clarify_panel
```

测试覆盖协议解析、流式剥离、回答注入、模型路由、OpenAI 兼容流式/非流式、Anthropic/Gemini 原生适配。

校验一段模型输出的面板 JSON：

```bash
python tools/validate_panel.py sample.txt
```

### 打包

```powershell
python -m pip install -r requirements-dev.txt
.\scripts\build_exe.ps1
```

产物：`dist/ClarifyPanel.exe`。

---

## Roadmap

- [ ] 支持客户端自定义会话头
- [ ] Claude/Gemini 原生 tools
- [ ] 一键安装器 / 托盘图标
- [ ] 多会话面板
- [ ] 面板内直接编辑“已完成/记忆”
- [ ] 通过客户端 API 直接回传回答（如果客户端提供）
- [ ] 更多客户端适配模板

---

## 文档与支持

- [客户端接入](docs/CLIENTS.md)
- [上游模型服务](docs/PROVIDERS.md)
- [协议与流式剥离](docs/PROTOCOL.md)
- [架构设计](docs/DESIGN.md)
- [排错指南](docs/TROUBLESHOOTING.md)
- [打包与发布](docs/PUBLISHING.md)
- [更新日志](CHANGELOG.md)
- [贡献指南](CONTRIBUTING.md)
- [安全策略](SECURITY.md)

---

## License

[MIT](LICENSE) © 2026 miaofengyi17
