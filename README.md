# 课程群通知转日程

把临时补课、调课等通知转成可确认的课程日程。本机通过 SQLite 保存记录，可以导出 iCalendar。需要 Python 3.11+，无第三方 Python 依赖。

## 离线运行

```powershell
python main.py add --title "软件工程补课" --start "2026-12-25 14:00" --end "2026-12-25 15:30" --location "教学楼 A101"
python main.py list
python main.py export example.ics
python -m unittest discover -s tests -v
```

输入按北京时间解释。记录默认存到 `.calendar/events.db`。通过 `python main.py --db 其他路径 ...` 可使用另一份数据库。完全相同的记录不会重复入库，导出会保留已有同名文件。

## 可选模型功能

在 PowerShell 当前会话设置环境变量 `CALENDAR_API_URL`（完整 HTTPS Chat Completions 地址）、`CALENDAR_MODEL` 和 `CALENDAR_API_KEY`。`.env.example` 是字段清单。程序读取环境变量，密钥应在本机单独设置。

```powershell
$env:CALENDAR_API_URL = "https://你的服务地址/v1/chat/completions"
$env:CALENDAR_MODEL = "你的模型名"
python main.py suggest --file notice.txt
```

运行 `suggest` 会向所配置的服务发送通知正文。看到候选后，输入 `e` 可逐项修改，回车保留原值。检查完成后输入 `y` 才会保存，输入 `n` 取消。只在愿意分享该内容时使用模型功能，演示可用虚构通知。模型缺少字段、返回格式有误或请求失败时，可以继续使用 `add`。真实接口需要自行配置，本项目测试用假模型验证确认与失败流程。

## 项目材料

- [需求与验收标准](docs/spec.md)
- [AI 协作日志](docs/ai-log.md)
- [开发进度](docs/progress.md)

## 验证模型

仓库提供两条[虚构通知](docs/examples/)供本地验证。配置好接口后，可执行 `python main.py suggest --file docs/examples/complete.txt` 检查编辑、确认和入库，再换成 `pending.txt` 检查时间待定时的拒绝流程。两条通知均不含个人或真实群聊信息。
