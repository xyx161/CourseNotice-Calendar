# 课程群通知转日程

我选了「课程群通知转日程」作为实践题目。补课和调课通知容易被群消息刷走，这个工具可以把时间和地点记下来，存到本机，也可以导出成日历文件。运行需要 Python 3.11 或更新版本。

## 离线运行

```powershell
python main.py add --title "软件工程补课" --start "2026-12-25 14:00" --end "2026-12-25 15:30" --location "教学楼 A101"
python main.py list
python main.py export example.ics
python -m unittest discover -s tests -v
```

输入时请用北京时间。日程默认保存在 `.calendar/events.db`。通过 `python main.py --db 其他路径 ...` 可使用另一份数据库。重复录入同一条日程只会保存一次。导出时请选一个尚未使用的文件名。

## 可选模型功能

要试用 AI 提取，需要先在运行项目的 PowerShell 窗口设置三个环境变量 `CALENDAR_API_URL`（完整 HTTPS Chat Completions 地址）、`CALENDAR_MODEL` 和 `CALENDAR_API_KEY`。`.env.example` 是字段清单。请在本机设置密钥，避免提交到仓库。

```powershell
$env:CALENDAR_API_URL = "https://你的服务地址/v1/chat/completions"
$env:CALENDAR_MODEL = "你的模型名"
python main.py suggest --file notice.txt
```

执行 `suggest` 时，程序会把通知正文发给你配置的模型服务。拿到结果后，先看看课程名、时间和地点是否正确。需要改就输入 `e`，某一项直接回车会保留原值。核对完输入 `y` 保存，或者输入 `n` 取消。试用时可以用下面的虚构通知。接口没配好、请求失败或返回的日程不完整时，仍然可以用 `add` 手动录入。自动化测试用模拟响应检查了确认和失败流程，本机 Qwen3.5 2B 已用两条虚构通知试跑，云接口尚未试跑。

### 使用本机 Ollama

启动 Ollama 并准备好 `qwen3.5:2b` 后，在运行项目的 PowerShell 窗口执行：

```powershell
$env:CALENDAR_API_URL = "http://127.0.0.1:11434/v1/chat/completions"
$env:CALENDAR_MODEL = "qwen3.5:2b"
python main.py suggest --file docs/examples/complete.txt
```

本机模式会将通知直接发给这台电脑上的 Ollama，无需 API 密钥。

## 项目材料

- [需求与验收标准](docs/spec.md)
- [AI 协作日志](docs/ai-log.md)
- [开发进度](docs/progress.md)

## 验证模型

仓库提供两条[虚构通知](docs/examples/)供本地验证。配置好接口后，可执行 `python main.py suggest --file docs/examples/complete.txt` 检查编辑、确认和入库，再换成 `pending.txt` 检查时间待定时的拒绝流程。两条通知均不含个人或真实群聊信息。
