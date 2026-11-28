# ClarifyPanel 协议 v1

ClarifyPanel 不是另一个模型。它是一个本地 OpenAI 兼容网关：在把请求转发给上游模型前，注入一份隐藏协议；模型正常回答时，在末尾附带一个 `clarify-panel` JSON 块；网关解析后从客户端可见文本中剥离，并把面板推给桌面悬浮窗。

## 1. 请求流程

```text
AI 客户端
  │  POST /v1/chat/completions（OpenAI 格式，含完整 messages）
  ▼
ClarifyPanel 本地网关
  ├─ 计算会话指纹（通常取第一条 user 消息）
  ├─ 注入协议 system message
  ├─ 如果面板里记录过回答，把回答附到最后一条 user 消息
  ├─ 路由到上游（DeepSeek / OpenAI / Claude / Gemini / …）
  ├─ 流式转发正常回答；遇到隐藏块就停止转发
  └─ 解析 JSON → 更新桌面面板
        │
        ▼
桌面悬浮窗：理解 / 记忆 / 已完成 / 知识 / 风险 / 3 个问题
```

## 2. 协议 system message

网关在每次上游请求里加入 `clarify_panel.protocol.PROTOCOL_SYSTEM`。核心要求：

- 正常回答照常写；
- 回答末尾追加一个 ` ```clarify-panel ` 代码块；
- `questions` 恰好 3 个；
- 每个问题 2–4 个可点选答案；
- 内容基于真实对话状态；
- 不要向用户解释这个块；
- 块后不要再写其他内容。

如果客户端已有 system message，协议会追加到第一条 system/developer；没有则新建一条。

## 3. 面板 JSON

````markdown
```clarify-panel
{
  "_clarify": "v1",
  "task": "用 C++ 实现一个五子棋程序",
  "understanding": "用户想要一个可编译运行的 C++ 五子棋。当前暂按 15×15、控制台、双人对战理解。",
  "memory": [
    "用户指定使用 C++",
    "用户没有提供编译器版本"
  ],
  "done": [
    "用二维数组表示棋盘",
    "实现四方向五连检测"
  ],
  "knowledge": [
    "胜负判断要扫描横、竖、两条对角线并处理边界",
    "棋盘填满且无人五连时需要判平局"
  ],
  "risks": [
    "用户可能想要 Qt/Web 图形界面，控制台方案会返工"
  ],
  "questions": [
    {
      "id": "q1",
      "question": "五子棋的界面形态选哪一种？",
      "why": "控制台、Qt 和 Web 的代码结构与验收方式完全不同。",
      "options": ["控制台（最快跑通）", "Qt 桌面窗口", "Web 前端"],
      "recommended": "控制台（最快跑通）"
    },
    {
      "id": "q2",
      "question": "需要 AI 对手吗？",
      "why": "决定是否实现搜索/评估函数。",
      "options": ["先做双人对战", "简单启发式 AI", "Minimax + α-β 剪枝"],
      "recommended": "先做双人对战"
    },
    {
      "id": "q3",
      "question": "棋盘和胜负规则按哪种标准？",
      "why": "决定棋盘大小、获胜条件和测试样例。",
      "options": ["15×15，五连获胜", "自定义棋盘大小", "加入禁手/特殊规则"],
      "recommended": "15×15，五连获胜"
    }
  ]
}
```
````

### 字段

| 字段 | 类型 | 含义 |
|---|---|---|
| `_clarify` | string | 固定 `v1` |
| `task` | string | 当前任务一句话 |
| `understanding` | string | 当前理解，含假设 |
| `memory` | string[] | 记住的用户约束/上下文 |
| `done` | string[] | 已完成/已确认 |
| `knowledge` | string[] | 需要注意的知识、边界、坑 |
| `risks` | string[] | 仍可能理解错的地方 |
| `questions` | object[] | 恰好 3 个澄清问题 |

`questions[].id` 用于把用户回答绑定到问题；`options` 是用户可以一键选择的猜测答案；`recommended` 是推荐项。

## 4. 解析与剥离

`clarify_panel/protocol.py`：

- 查找最后一个 `"_clarify"`；
- 从对应的 `{` 开始做字符串感知的括号配对；
- 找到前后的代码围栏并一起移除；
- 修复尾逗号；
- 限制字段长度、数组数量、最多 3 个问题；
- 如果 `recommended` 不在 options 中，自动插入；
- 没有 `task/understanding/memory/done/questions` 的对象视为无效。

### 非流式

```python
panel = parse_panel(content)
clean = strip_panel(content)
```

### 流式

`StreamingPanelFilter` 保留 120 个字符的尾巴，避免 `"_clarify"` 被拆到两个 chunk 时泄漏；一旦看到标记，就停止向客户端转发后续文本。完整内容仍会累积用于解析。

## 5. 用户回答如何回到模型

桌面面板点“记录回答”后，网关把回答暂存在当前会话：

```text
【ClarifyPanel 澄清回答】
1. 五子棋的界面形态选哪一种？
   回答：控制台（最快跑通）

请把这些回答视为用户对上一轮澄清问题的选择，基于它们继续当前任务；回答末尾仍要更新 ClarifyPanel JSON 块。
```

下一轮客户端请求到来时，网关把这段文本附加到**最后一条 user 消息**，模型因此看到回答。

### 为什么还需要在客户端发一条消息？

网关无法主动让客户端发送请求。它只能在客户端下一次请求时注入回答。所以流程是：

1. 面板里记录回答；
2. 到 AI 客户端发送任意一条消息（例如“继续”）；
3. 网关把回答附加到这条消息，模型继续。

面板会提供“复制‘继续’提示”，减少操作成本。

## 6. 会话识别

OpenAI Chat Completions 没有统一的 conversation id。网关默认用**第一条 user 消息的哈希**作为会话 key：

- 多数客户端会在每轮重发完整历史，第一条 user 消息稳定；
- 同一个首条消息的多个会话可能碰撞（很少见）；
- 切换新对话时，第一条 user 消息变化，面板状态切换。

以后可以支持客户端自定义 `X-ClarifyPanel-Session` 请求头，做更精确的会话隔离。

## 7. 工具调用

- OpenAI 兼容上游：`tools`、`tool_choice`、流式 `tool_calls` 会透传；协议块通常在最终回答里；
- Claude / Gemini 原生适配器目前只支持文本，收到 `tools` 会返回清晰的 400；
- 需要工具的客户端（Cline 等）请使用 OpenAI 兼容上游（DeepSeek、OpenAI、OpenRouter 等），或等待原生适配器支持。

## 8. 调试

```bash
# 查看网关状态
curl http://127.0.0.1:8765/health

# 查看路由模型
curl http://127.0.0.1:8765/v1/models
```

日志：`~/.clarify_panel/app.log`。  
面板状态：`GET http://127.0.0.1:8765/api/state`。
