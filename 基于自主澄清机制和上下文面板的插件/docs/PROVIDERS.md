# 上游模型服务

ClarifyPanel 内置 15 个预设。设置页可以为每个服务填 Base URL、API Key、模型名和启用状态。

## 1. 预设一览

| ID | 名称 | 协议 | 默认 Base URL | 示例模型 |
|---|---|---|---|---|
| `deepseek` | DeepSeek | OpenAI | `https://api.deepseek.com/v1` | `deepseek-chat` |
| `openai` | OpenAI / ChatGPT API | OpenAI | `https://api.openai.com/v1` | `gpt-4o-mini` |
| `anthropic` | Anthropic Claude | Anthropic | `https://api.anthropic.com` | `claude-sonnet-4-5` |
| `gemini` | Google Gemini | Gemini | `https://generativelanguage.googleapis.com` | `gemini-2.0-flash` |
| `qwen` | 通义千问 / 百炼 | OpenAI | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` |
| `moonshot` | Kimi | OpenAI | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` |
| `zhipu` | 智谱 GLM | OpenAI | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` |
| `siliconflow` | 硅基流动 | OpenAI | `https://api.siliconflow.cn/v1` | `deepseek-ai/DeepSeek-V3` |
| `openrouter` | OpenRouter | OpenAI | `https://openrouter.ai/api/v1` | `openai/gpt-4o-mini` |
| `groq` | Groq | OpenAI | `https://api.groq.com/openai/v1` | `llama-3.3-70b-versatile` |
| `mistral` | Mistral AI | OpenAI | `https://api.mistral.ai/v1` | `mistral-large-latest` |
| `xai` | xAI Grok | OpenAI | `https://api.x.ai/v1` | `grok-3-mini` |
| `ollama` | Ollama（本地） | OpenAI | `http://localhost:11434/v1` | `qwen2.5-coder:7b` |
| `lmstudio` | LM Studio（本地） | OpenAI | `http://localhost:1234/v1` | `local-model` |
| `custom` | 自定义 OpenAI 兼容 | OpenAI | 自填 | 自填 |

## 2. 两种协议

### OpenAI 兼容（推荐）

`POST {base_url}/chat/completions`

支持：

- 流式和非流式；
- `tools` / `tool_calls` 透传；
- 温度、max_tokens、stop、response_format 等参数；
- 绝大多数客户端。

如果 Base URL 只写到域名，网关会自动补 `/v1`；如果已经包含 `/v1` 或 `/chat/completions`，不会重复。

### Anthropic Messages

`POST {base_url}/v1/messages`

- 使用 `x-api-key` + `anthropic-version`；
- 系统提示合并；
- **暂不支持 tools**；Cline 等工具型客户端请使用 OpenAI 兼容上游（OpenRouter/DeepSeek/OpenAI）。
- 客户端请求 `stream=true` 时，网关会先拿完整回答，再合成 OpenAI SSE；不是逐 token 流式。

### Gemini GenerateContent

`POST {base_url}/v1beta/models/{model}:generateContent`

- 使用 `x-goog-api-key`；
- 系统提示转 `systemInstruction`；
- **暂不支持 tools**；
- 流式同样先拿完整回答再合成 SSE。

## 3. Key 从哪来

优先级：

1. 设置页里该服务的 API Key；
2. 客户端请求头：
   - `Authorization: Bearer ...`
   - `x-api-key`
   - `x-goog-api-key`
3. 首次启动时读取环境变量：
   - `DEEPSEEK_API_KEY`、`OPENAI_API_KEY`、`ANTHROPIC_API_KEY`、`GEMINI_API_KEY`、`DASHSCOPE_API_KEY`、`MOONSHOT_API_KEY`、`ZHIPU_API_KEY`、`SILICONFLOW_API_KEY`、`OPENROUTER_API_KEY`、`GROQ_API_KEY`、`MISTRAL_API_KEY`、`XAI_API_KEY`。

本地服务（Ollama、LM Studio、localhost）不要求 Key。

## 4. 模型路由

见 [`CLIENTS.md`](CLIENTS.md#模型路由)。常用：

```text
deepseek-chat             → DeepSeek
gpt-4o                    → OpenAI
claude-sonnet-4-5         → Anthropic
gemini-2.0-flash          → Gemini
qwen-plus                 → Qwen
openrouter/anthropic/claude-3.5-sonnet → OpenRouter
```

## 5. 连接测试

设置页选中服务 → **测试连接**。

- 用该服务的第一个模型发一条 `ping`；
- 显示上游返回内容或 HTTP 错误；
- 测试读的是当前表单值，不需要先保存。

## 6. 常见错误

| 错误 | 原因 | 处理 |
|---|---|---|
| 401 / 403 | Key 错误、权限不足 | 检查 Key、服务商控制台 |
| 404 | Base URL 少了 `/v1`、模型名错误 | 对照上表 |
| 400 tools | 用了 Claude/Gemini 原生 + tools | 换 OpenAI 兼容上游 |
| 429 | 限流/额度 | 等待或换服务 |
| 5xx | 上游波动 | 重试 |
| 连接超时 | 网络/代理/本地服务未启动 | 检查 Ollama/LM Studio |

更多排错：[`TROUBLESHOOTING.md`](TROUBLESHOOTING.md)。
