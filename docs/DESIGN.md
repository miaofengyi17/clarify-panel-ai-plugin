# 设计说明

## 1. 目标

让用户在自己的 AI 客户端里继续聊天，同时在桌面悬浮窗看到：

- 当前模型对任务的理解；
- 它记住的上下文；
- 已经做了/确认了什么；
- 还需要知道的知识、仍可能理解错的地方；
- 3 个可以由用户点击或自由输入回答的澄清问题；
- 用户回答可以回到当前模型，下一轮继续。

**不依赖浏览器，不要求客户端提供插件 SDK，不另开第二个模型。**

## 2. 为什么是“本地网关 + 桌面侧车”

AI 客户端大致分三类：

| 类型 | 能否注入 UI | 能否读取会话 |
|---|---|---|
| 浏览器网页 | 可以用浏览器扩展 | 可以读页面 DOM |
| 支持插件 API 的 APP | 可以写宿主插件 | 取决于宿主 API |
| 普通 AI 客户端 | 不能 | **但很多支持自定义 OpenAI Base URL** |

最后一类最广：Chatbox、Cherry Studio、Cline、Continue、Open WebUI、各种 OpenAI SDK 客户端。它们不需要插件 SDK，只要允许改 Base URL，就可以把请求指向本地网关。

因此选择：

```text
AI 客户端 → 本地 OpenAI 兼容网关 → 真实模型
                    ↓
              桌面悬浮面板
```

这不是“装进客户端 UI 的插件”，而是**客户端旁边的本地服务 + 桌面侧车**。它换来了跨客户端、无浏览器依赖、不需要改客户端源码。

## 3. 一次请求的流程

```mermaid
sequenceDiagram
    participant U as 用户
    participant C as AI 客户端
    participant G as 本地网关
    participant M as 上游模型
    participant P as 桌面面板

    U->>C: 提问
    C->>G: /v1/chat/completions（完整 messages）
    G->>G: 注入协议 system + 已记录回答
    G->>M: 转发请求
    M-->>G: 正常回答 + clarify-panel JSON
    G->>G: 解析 JSON、从可见文本剥离
    G-->>C: 正常回答（不含 JSON）
    G-->>P: 面板数据
    U->>P: 点击/输入澄清回答
    P->>G: 记录 pending answers
    U->>C: 发送“继续”
    C->>G: 下一轮请求
    G->>M: 把回答附加到最后一条 user 消息
    M-->>G: 更新后的回答 + 新面板
```

## 4. 模块

```text
clarify_panel/
├── app.py          启动网关 + 桌面面板 + CLI
├── config.py       配置、15 个上游预设、Key
├── protocol.py     协议 prompt、JSON 解析、流式过滤、注入
├── router.py       模型名 → 上游路由
├── gateway.py      FastAPI 网关、OpenAI/Anthropic/Gemini 适配
├── state.py        网关与 UI 的线程安全状态
├── server.py       uvicorn 后台线程
└── ui/
    ├── main_window.py       桌面悬浮面板
    ├── settings_window.py   端口/上游/Key/测试
    └── theme.py
```

## 5. 协议注入

每次请求：

1. 如果客户端已有 system/developer 消息，把协议追加到第一条；
2. 否则插入一条 system；
3. 若面板有 pending 回答，附加到最后一条 user 消息；
4. 转发到上游。

协议的完整文本在 `protocol.PROTOCOL_SYSTEM`。模型被要求：

- 正常回答；
- 末尾输出 ` ```clarify-panel ` JSON；
- 恰好 3 个问题；
- 不解释这个块；
- 块后不再写内容。

## 6. 流式剥离

普通文本 token 直接转发；`StreamingPanelFilter` 保留 120 字符尾巴，避免标记跨 chunk 泄漏。看到 `"_clarify"` 后，停止向客户端转发后续内容；完整内容仍累积用于解析。

对 OpenAI 兼容上游：

- 解析上游 SSE 的每个 `data:`；
- 只过滤 `choices[].delta.content`；
- 保留 `tool_calls`、`role`、`finish_reason` 等字段；
- 最后补一个 finish chunk 和 `[DONE]`。

对 Anthropic/Gemini：

- 先拿完整回答；
- 剥离面板；
- 合成 OpenAI SSE（不是逐 token）。

## 7. 回答回传

面板把回答写到 `GatewayState.pending`，按会话 key 存储。下一次客户端请求到达时：

- 取出 pending；
- 生成 `【ClarifyPanel 澄清回答】` 文本；
- 附加到最后一条 user 消息；
- 模型看到回答。

**为什么不让面板自动发送？** 网关是服务端，无法主动让客户端发请求。除非做客户端 UI 自动化（脆弱、平台相关），否则需要用户在客户端发一条“继续”。这是当前架构的明确取舍。

## 8. 会话识别

OpenAI Chat Completions 没有 conversation_id。默认：

```text
sha256(第一条 user 消息内容)[:16]
```

多数客户端每轮重发完整历史，首条消息稳定；新对话首条变化。碰撞概率低，但不是零。未来支持 `X-ClarifyPanel-Session` 请求头。

## 9. UI

- customtkinter 无边框悬浮窗；
- 暗色、可拖动、置顶、可收起；
- 网关地址、上下文卡片、问题卡片、pending 回答提示；
- 所有模型文本转义后展示；
- 每 250ms 拉取 state 快照，仅在面板/状态变化时重绘。

## 10. 限制

- 官方 ChatGPT/DeepSeek App 不允许自定义 Base URL，不能直接用；
- 客户端必须支持 OpenAI 兼容 Base URL；
- 客户端聊天记录里看不到注入的答案（模型能看到）；
- Claude/Gemini 原生适配器暂不支持 tools；
- 流式仅 OpenAI 兼容上游是真流式；
- 依赖模型遵守协议；漏掉面板时 UI 会提示；
- 本地网关绑定 `127.0.0.1`，没有远程鉴权。

## 11. 演进

1. 支持客户端自定义会话头；
2. 给 Cline/Continue 做更深的工具适配；
3. 支持 Anthropic/Gemini tools；
4. 一键启动/安装器；
5. 多会话面板；
6. 可选把回答通过客户端 API 直接发送（如果客户端提供）。
