# Changelog

## [0.3.0] — 2026-11-28

### Added

- 本地 OpenAI 兼容网关 `http://127.0.0.1:8765/v1`；
- 桌面悬浮上下文面板；
- 自主澄清：3 个可点击问题，带猜测答案、推荐项和自由输入；
- 回答/纠偏记录并注入下一轮请求；
- 15 个上游预设：DeepSeek、OpenAI、Claude、Gemini、Qwen、Kimi、GLM、SiliconFlow、OpenRouter、Groq、Mistral、xAI、Ollama、LM Studio、自定义；
- 协议注入、流式剥离、非流式剥离；
- 模型路由、Key 透传、连接测试；
- OpenAI 兼容流式/非流式，Anthropic/Gemini 原生适配；
- Windows 打包脚本。

### Notes

- 官方 ChatGPT/DeepSeek App 不支持自定义 Base URL；
- Claude/Gemini 原生适配器暂不支持 tools；
- 记录回答后需要到客户端发送一条“继续”；
- 流式只有 OpenAI 兼容上游是逐 token。
