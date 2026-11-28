# 客户端接入

ClarifyPanel 对外是一个**本地 OpenAI 兼容网关**：

```text
http://127.0.0.1:8765/v1
```

任何允许自定义 OpenAI Base URL 的客户端都可以接入。下面是常见客户端的通用配置位置，具体菜单名称以你安装的版本为准。

## 通用原则

| 设置项 | 填什么 |
|---|---|
| Base URL / API Host | `http://127.0.0.1:8765/v1` |
| API Key | 你的上游 Key；也可以填占位符，把真实 Key 配在 ClarifyPanel 设置里 |
| Model | `deepseek-chat`、`gpt-4o`、`claude-sonnet-4-5`、`gemini-2.0-flash` 等 |
| 强制路由 | `provider/model`，例如 `deepseek/deepseek-chat`、`openai/gpt-4o` |

> 如果客户端在 Base URL 后面自动补 `/chat/completions`，填到 `/v1` 即可。  
> 如果客户端要求 `https://`，可以先用 `http://127.0.0.1` 试；部分客户端会拒绝非 HTTPS，此时需要反向代理加本地证书，或者换客户端。

## 1. Chatbox

常见路径：

```text
设置 → 模型提供方 → 添加自定义提供方 / OpenAI API
```

填写：

```text
API Host: http://127.0.0.1:8765/v1
API Key:  你的 DeepSeek/OpenAI/... Key（或占位符）
Model:    deepseek-chat
```

如果 Chatbox 要求从模型列表选择，先点“获取模型”，或手动输入模型名。

## 2. Cherry Studio

常见路径：

```text
设置 → 模型服务 → OpenAI → API 地址
```

填写：

```text
API 地址: http://127.0.0.1:8765/v1
API 密钥: 你的上游 Key
模型:     deepseek-chat
```

也可以在“模型”里手动添加 `gpt-4o`、`claude-sonnet-4-5` 等；模型名会由网关路由到对应上游。

## 3. Cline（VS Code 扩展）

常见路径：

```text
Cline 设置 → API Configuration → API Provider: OpenAI Compatible
```

填写：

```text
Base URL: http://127.0.0.1:8765/v1
API Key:  你的上游 Key
Model ID: deepseek-chat
```

Cline 会发送工具调用。**请使用 OpenAI 兼容上游**（DeepSeek、OpenAI、OpenRouter 等），不要选 Claude/Gemini 原生适配器，否则网关会返回“暂不支持工具调用”。

## 4. Continue（VS Code / JetBrains）

Continue 的配置文件通常是 `~/.continue/config.yaml` 或 `config.json`。OpenAI 兼容配置示例：

```yaml
models:
  - name: clarify-deepseek
    provider: openai
    model: deepseek-chat
    apiBase: http://127.0.0.1:8765/v1
    apiKey: your-key
```

不同 Continue 版本的字段名可能是 `apiBase` / `apiBaseUrl`，以官方文档为准。

## 5. Open WebUI

常见路径：

```text
Admin Settings → Connections → OpenAI API
```

填写：

```text
API Base URL: http://127.0.0.1:8765/v1
API Key:      你的上游 Key
```

然后在模型列表里选择 `deepseek-chat` 等。

## 6. OpenAI Python SDK

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://127.0.0.1:8765/v1",
    api_key="your-key",
)

resp = client.chat.completions.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": "用 C++ 写一个五子棋程序"}],
)
print(resp.choices[0].message.content)
```

## 7. curl

```bash
curl http://127.0.0.1:8765/v1/chat/completions \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer your-key" \
  -d '{
    "model": "deepseek-chat",
    "messages": [{"role": "user", "content": "用 C++ 写一个五子棋程序"}]
  }'
```

## 官方 ChatGPT / DeepSeek App 可以吗？

**不行。** 官方 ChatGPT、DeepSeek 手机/桌面 App 不提供“自定义 OpenAI Base URL”的入口，也不会加载第三方插件。ClarifyPanel 接入的是**允许改 Base URL 的客户端**，底层可以调用 DeepSeek、OpenAI、Claude、Gemini 等模型。

可以理解为：

```text
ClarifyPanel = 本地网关 + 桌面面板
客户端      = 你习惯的聊天界面（Chatbox / Cherry / Cline / Continue…）
上游模型    = DeepSeek / OpenAI / Claude / Gemini / Qwen / Kimi…
```

## 常见客户端选择

| 客户端 | 适合 | 注意 |
|---|---|---|
| Chatbox | 通用聊天、简单配置 | 需要支持自定义 API Host |
| Cherry Studio | 多模型管理 | 在 OpenAI 兼容服务里填本地地址 |
| Cline | VS Code 编程 Agent | 必须用 OpenAI 兼容上游，工具调用会透传 |
| Continue | VS Code / JetBrains | 改 config 文件 |
| Open WebUI | 自建 Web 聊天 | 管理员连接设置 |
| 任意 OpenAI SDK | 脚本/自建应用 | `base_url` 指向本地网关 |

## 模型路由

网关按顺序判断：

1. `provider/model`：强制指定上游；
2. 完全匹配预设模型名；
3. 常见前缀：`deepseek-`、`gpt-`、`claude-`、`gemini-`、`qwen-`、`kimi-`、`glm-`、`grok-` 等；
4. 默认上游（设置里可选）。

示例：

| 客户端 model | 路由 |
|---|---|
| `deepseek-chat` | DeepSeek |
| `gpt-4o` | OpenAI |
| `claude-sonnet-4-5` | Anthropic |
| `gemini-2.0-flash` | Gemini |
| `openrouter/anthropic/claude-3.5-sonnet` | OpenRouter |
| `my-private-model` | 默认上游，或自定义 |

如果模型名有歧义，用 `provider/model` 最稳。
