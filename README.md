# 课程群通知转日程

我选了「课程群通知转日程」作为实践题目。补课和调课通知容易被群消息刷走，这个工具可以把时间和地点记下来，存到本机，也可以导出成日历文件。运行需要 Python 3.11 或更新版本。

## Windows 桌面版

在项目目录双击 `启动课程日程.cmd`，或运行 `python desktop.py`。需要 Python 3.11 或更新版本及 Tkinter。源码运行时，PNG 导出另外需要 Pillow，打包版已包含。桌面版和从项目目录运行的命令行版默认共用 `.calendar/events.db`。

可以粘贴课程群通知并点击「提取文字」，也可以点击「选择截图」，选取不超过 8 MB 的 PNG 或 JPEG 图片。截图会直接交给所选模型识别。核对或修改课程、时间和地点后，可以点击「导出这条日程」，或点击「保存日程」将它加入本机列表。窗口下方可查看已保存的日程，也可以点击「导出列表」。导出页面可选 PNG 表格图片，方便查看或分享，或选 ICS 日历文件，导入日历应用。启动本机 Ollama 并准备好 `qwen3.5:2b` 后即可提取，无需设置密钥。也可以在表单里直接手动录入。

启动后先选择本机 Ollama 或云端 API，再进入日程页。之后可通过「模型设置」切换。云端模式填写完整的 HTTPS Chat Completions 地址、模型名称和 API 密钥。通知会发送给所填服务，云端识图需要该服务和模型支持图片输入。发送截图前，软件会提示确认。设置仅在本次运行期间保留，密钥通过当前进程的环境变量供请求读取。重新打开程序时默认选用本机 Ollama。

### 使用 Windows EXE

在 64 位 Windows 上，将 `CourseNoticeCalendar.exe` 放到有写入权限的文件夹，再双击运行。手动录入、查看和导出可离线使用，无需安装 Python。使用本机模式提取时，请启动 Ollama 并安装 `qwen3.5:2b`。云端模式使用你配置的服务。程序默认在 EXE 旁的 `.calendar/events.db` 中保存日程。将 EXE 放在项目根目录即可沿用该目录原有的日程。

## 离线运行

```powershell
python main.py add --title "软件工程补课" --start "2026-12-25 14:00" --end "2026-12-25 15:30" --location "教学楼 A101"
python main.py list
python main.py export example.ics
```

输入时请用北京时间。日程默认保存在 `.calendar/events.db`。通过 `python main.py --db 其他路径 ...` 可使用另一份数据库。重复录入同一条日程只会保存一次。导出时请选一个尚未使用的文件名。

## 从通知提取日程

### 使用本机 Ollama

安装并启动 [Ollama](https://ollama.com/download)，首次使用时下载约 2.7 GB 的 Qwen3.5 2B。然后在项目目录打开 PowerShell，运行以下命令。模型在本机运行，无需 API 密钥。

```powershell
ollama pull qwen3.5:2b
$env:CALENDAR_API_URL = "http://127.0.0.1:11434/v1/chat/completions"
$env:CALENDAR_MODEL = "qwen3.5:2b"
python main.py suggest --file docs/examples/complete.txt
```

核对课程、时间和地点后，输入 `y` 保存、`n` 取消，或输入 `e` 逐项修改。修改时直接回车会保留原值。模型服务不可用时，可以继续使用 `add` 手动录入。

### 使用云端模型

如果使用兼容 Chat Completions 的云端服务，在运行项目的 PowerShell 窗口配置以下变量。通知正文会发送给所配置的服务。密钥只在本机设置，避免提交到 Git。

```powershell
$env:CALENDAR_API_URL = "https://你的服务地址/v1/chat/completions"
$env:CALENDAR_MODEL = "你的模型名"
$env:CALENDAR_API_KEY = "你的 API 密钥"
python main.py suggest --file docs/examples/complete.txt
```

[`.env.example`](.env.example) 列出了可用配置项。以上 PowerShell 命令仅设置当前窗口的环境变量。

## 验证

- [完整通知](docs/examples/complete.txt)应提取出软件工程补课、2026-12-25 14:00–15:30、教学楼 A101。确认后可用 `python main.py list` 查看。
- [时间待定通知](docs/examples/pending.txt)可用 `python main.py suggest --file docs/examples/pending.txt` 检查。程序会提示信息不完整，日程不会入库。
- 两条虚构通知已通过本机 Qwen3.5 2B 实测。自动化测试可用 `python -m unittest discover -s tests -v` 运行，共 20 项。PNG 测试需要 Pillow 和 Windows 中文字体。缺少这些依赖时，仅跳过两项 PNG 测试。另用两张虚构截图验证了本机识图。完整通知可提取，时间待定时不会生成候选。云端接口暂未实测。

## 项目材料

- [需求与验收标准](docs/spec.md)
- [AI 协作日志](docs/ai-log.md)
- [验证与审查记录](docs/review.md)
- [开发进度](docs/progress.md)
