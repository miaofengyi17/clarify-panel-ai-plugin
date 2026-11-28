# 排错指南

## 1. 启动

### `ModuleNotFoundError`

```bash
python -m pip install -r requirements.txt
python -m clarify_panel
```

如果使用虚拟环境，确认激活的是同一个 Python。

### 端口被占用

默认 `8765`。换端口：

```bash
python -m clarify_panel --port 8766
```

或在桌面面板设置里修改，保存后自动重启网关。

### 桌面窗口没出现

`--headless` 只启动网关。去掉它：

```bash
python -m clarify_panel
```

无桌面环境（SSH/CI）只能使用 `--headless`，然后用 curl/客户端访问。

### 窗口跑到屏幕外

默认贴右上角；拖动标题栏移动。多显示器/缩放变化后重启应用。

## 2. 客户端连不上

### Base URL 应该填什么

```text
http://127.0.0.1:8765/v1
```

不是 `http://127.0.0.1:8765`（少 `/v1`），也不是 `/v1/chat/completions`（重复）。

### 客户端要求 HTTPS

有些客户端只接受 HTTPS。可以：

- 换一个允许 HTTP localhost 的客户端；
- 或在本地做 HTTPS 反向代理（自签证书）；
- 或在客户端里关闭证书校验（不推荐）。

### 找不到“自定义 Base URL”

官方 ChatGPT/DeepSeek 客户端没有这个入口。请使用 Chatbox、Cherry Studio、Cline、Continue、Open WebUI 等支持 OpenAI 兼容 API 的客户端。

### 401 / 403

- 客户端填的 Key 会透传给上游；如果 Key 是占位符，模型服务会拒绝；
- 在 ClarifyPanel 设置里给对应上游填真实 Key；
- 检查服务商控制台权限/余额。

### 404

- Base URL 少了 `/v1`；
- 模型名不对；
- 路由到了错误的上游。用 `provider/model` 强制路由，例如 `deepseek/deepseek-chat`。

### 429

限流/额度。等待或换模型/服务。

### 超时

- 本地 Ollama：`ollama serve` 是否运行；
- 网络/代理；
- 上游流式是否被中间层阻断；
- 原生 Claude/Gemini 是“先完整回答再合成流”，首 token 会慢。

## 3. 面板不出现

### 先确认请求经过了网关

```bash
curl http://127.0.0.1:8765/health
curl http://127.0.0.1:8765/api/state
```

如果 `/api/state` 没有请求计数，客户端没有连到网关。

### 模型没有输出面板 JSON

面板状态会显示“本轮回答没有附带面板”。处理：

- 换一个指令遵循更强的模型；
- 降低温度；
- 在客户端重新发一次；
- 检查模型是否把 JSON 放进了工具调用或代码示例。

### JSON 被客户端显示出来

说明流式剥离没有生效或模型把块放在了异常位置。看 `~/.clarify_panel/app.log`；用非流式请求测试：

```bash
curl http://127.0.0.1:8765/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer your-key" \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"写五子棋"}]}'
```

如果非流式正常，问题在客户端流式解析。

## 4. 回答记录后模型没反应

这是设计取舍：

1. 面板点“记录回答”后，回答暂存在网关；
2. 你需要在 AI 客户端发送一条消息（例如“继续”）；
3. 网关会把回答附加到这条消息，模型才看到。

面板会提供“复制‘继续’提示”。点它，粘贴到客户端发送即可。

如果发送后模型仍不知道回答：

- 检查 `/api/state` 的 `pending_answers` 是否变 false；
- 确认客户端仍在同一个会话（首条 user 消息不能变）；
- 新开对话会换会话 key。

## 5. 工具调用客户端（Cline 等）

- 必须使用 OpenAI 兼容上游（DeepSeek/OpenAI/OpenRouter 等）；
- Claude/Gemini 原生适配器收到 `tools` 会返回 400；
- 工具调用流会透传，面板通常在最终回答出现；
- 如果客户端把整个对话放在 tool 消息里，会话 key 可能变化，建议新对话重新开始。

## 6. 设置与 Key

### Key 存在哪里

```text
~/.clarify_panel/config.json
```

明文 JSON，仅本机。不要提交到 Git。共享电脑请使用独立账户/加密磁盘。

### 客户端 Key 和设置 Key 的优先级

设置页里该上游的 Key 优先；为空时使用客户端请求头。本地服务不需要 Key。

### 端口修改后

设置页保存后会自动停掉旧网关、启动新端口；客户端 Base URL 也要同步修改。

## 7. 桌面 UI

### 中文显示方块

Linux 安装中文字体：

```bash
sudo apt install fonts-noto-cjk
```

Windows 默认使用 Microsoft YaHei UI。

### 面板太窄/太宽

面板宽度固定 430 逻辑像素；可拖动、可收起。多显示器缩放不同可在设置里关闭置顶后重启。

### 窗口没有任务栏图标

主窗口是无边框悬浮窗；用右上角 `✕` 关闭，或从终端结束进程。

## 8. 日志与诊断

```bash
python -m clarify_panel --diagnose
```

日志：

```text
~/.clarify_panel/app.log
```

提交 issue 请附：

- 操作系统、Python 版本；
- `--diagnose` 输出（**隐藏 Key**）；
- 客户端名称；
- 请求/响应（脱敏）；
- 日志片段。

不要把 API Key、完整私人对话、Cookie 贴到 issue。
