# Contributing

## 开发环境

```bash
git clone https://github.com/miaofengyi17/clarify-panel.git
cd clarify-panel
python -m venv .venv
# Windows:
.\.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
python -m clarify_panel
```

## 提交前检查

```bash
python -m unittest discover -s tests -v
python -m compileall -q clarify_panel
python -m clarify_panel --diagnose
```

UI 改动附截图。网关/协议改动附最小复现或测试。

## 代码结构

- `protocol.py`：协议 prompt、解析、流式过滤、注入；
- `gateway.py`：FastAPI 路由与上游适配；
- `router.py`：模型名路由；
- `state.py`：线程安全状态；
- `server.py`：uvicorn 线程；
- `ui/`：customtkinter 面板与设置。

新增上游协议：

1. 在 `config.PRESETS` 增加预设；
2. 在 `gateway.py` 增加请求/响应转换；
3. 在 `tests/test_native.py` 增加 mock 测试；
4. 更新 `docs/PROVIDERS.md`。

新增 OpenAI 兼容客户端通常不需要改代码，只需要文档里的 Base URL 配置。

## 约束

- 不引入第二个模型做面板分析；
- 不把 API Key、Cookie、私人对话提交到仓库；
- 用户/模型文本必须转义后再渲染；
- 网关默认只绑定 `127.0.0.1`；
- 协议变更保持 `v1` 向后兼容，新增字段必须可选。

## 报告问题

附：

- OS / Python；
- `python -m clarify_panel --diagnose`（隐藏 Key）；
- 客户端名称；
- 复现步骤；
- 请求/响应（脱敏）；
- `~/.clarify_panel/app.log` 相关片段。

**不要提交** API Key、完整私人对话、Cookie。
