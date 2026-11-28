# 发布与分发

## 1. 发布前检查

```bash
python -m unittest discover -s tests -v
python -m compileall -q clarify_panel
python -m clarify_panel --diagnose
```

手动验证：

- [ ] `python -m clarify_panel` 启动网关和悬浮窗；
- [ ] `/health`、`/v1/models` 可访问；
- [ ] 客户端 Base URL 指向 `http://127.0.0.1:8765/v1` 后能聊天；
- [ ] 回答末尾 JSON 被剥离，面板出现；
- [ ] 3 个问题可展开，选项可点；
- [ ] 记录回答后，在客户端发“继续”，下一轮模型看到回答；
- [ ] 设置页能保存上游 Key、测试连接；
- [ ] 仓库里没有真实 Key、私人对话、日志。

## 2. 打 wheel / sdist

```bash
python -m pip install build
python -m build
```

产物在 `dist/`。

## 3. Windows 免安装 exe

```powershell
python -m pip install -r requirements-dev.txt
.\scripts\build_exe.ps1
```

产物：

```text
dist/ClarifyPanel.exe
```

PyInstaller 脚本包含：

- `clarify_panel/assets`；
- customtkinter 资源；
- `uvicorn` / `fastapi` hidden imports。

首次启动 SmartScreen 可能提示，选择“更多信息 → 仍要运行”。

## 4. GitHub Release

```bash
git tag v0.3.0
git push origin v0.3.0
```

Release 附件：

- `ClarifyPanel.exe`（Windows）；
- 源码 zip（GitHub 自动生成）；
- 可选 wheel。

Release 说明写清：

- 这是本地网关 + 桌面面板，不是官方 ChatGPT/DeepSeek 插件；
- 只支持允许自定义 Base URL 的客户端；
- 不需要为面板单独申请模型 Key；
- 官方 App 不支持自定义 Base URL。

## 5. 包管理器（可选）

如果发布到 PyPI：

```bash
python -m build
python -m twine upload dist/*
```

用户：

```bash
pip install clarify-panel
clarify-panel
```

注意：`clarify-panel` 命令会启动本地网关和 GUI；`--headless` 只启动网关。

## 6. 安全与隐私说明

发布页建议写：

```text
ClarifyPanel 是本地运行的 OpenAI 兼容网关 + 桌面面板。
它不收集遥测，不上传对话到自有服务器。
它会把协议注入到你配置的上游模型请求，并把用户回答附加到下一轮请求。
API Key 保存在 ~/.clarify_panel/config.json，明文，仅本机。
```

不要承诺“所有 AI 客户端通用”：官方 App 不支持自定义 Base URL，部分客户端要求 HTTPS，部分客户端不支持自定义 API Host。

## 7. 版本管理

- `clarify_panel/__init__.py` 的 `__version__`
- `pyproject.toml` 的 version
- `CHANGELOG.md`
- Git tag

保持四者一致。
