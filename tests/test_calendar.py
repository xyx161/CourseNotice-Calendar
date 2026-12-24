import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from calendar_model import Event
from extractor import MAX_RESPONSE_BYTES, ModelError, request_model, suggest, suggest_screenshot
from desktop import CalendarWindow
from ics import export
from main import main
from storage import Calendar

try:
    from PIL import Image
except ImportError:
    Image = None

FONT_DIR = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
PNG_READY = Image is not None and any(
    (FONT_DIR / name).is_file() for name in ("msyh.ttc", "simhei.ttf", "simsun.ttc")
)

VALID = {"title":"软件工程","start":"2026-12-25 14:00",
         "end":"2026-12-25 15:30","location":"教学楼 A101"}

class CalendarTests(unittest.TestCase):
    def setUp(self):
        self.base = Path(tempfile.mkdtemp(prefix="notice-calendar-test-"))
        self.db = self.base / "events.db"

    def cli(self, *args, **kwargs):
        with contextlib.redirect_stdout(io.StringIO()) as output, contextlib.redirect_stderr(io.StringIO()):
            status = main(["--db", str(self.db), *args], **kwargs)
        return status, output.getvalue()

    def test_manual_add_and_list_without_model(self):
        def fail(_):
            self.fail("手动功能不应调用模型")
        code, _ = self.cli("add", *(x for item in VALID.items() for x in ("--"+item[0],item[1])), complete=fail)
        self.assertEqual(code, 0)
        self.assertIn("软件工程", self.cli("list", complete=fail)[1])

    def test_duplicate_and_order_survive_reopening(self):
        db = Calendar(self.db)
        event = Event.parse(VALID)
        self.assertTrue(db.add(event))
        self.assertFalse(db.add(event))
        earlier = Event.parse(dict(VALID, start="2026-12-24 14:00", end="2026-12-24 15:30"))
        db.add(earlier)
        self.assertEqual(Calendar(self.db).list(), [earlier,event])

    def test_invalid_date(self):
        with self.assertRaises(ValueError):
            Event.parse(dict(VALID,start="2026-02-30 13:00"))

    def test_end_must_follow_start(self):
        with self.assertRaises(ValueError):
            Event.parse(dict(VALID,end=VALID["start"]))

    def test_title_length_and_control_characters(self):
        for title in ("", "课"*101, "课程\n通知"):
            with self.subTest(title=title), self.assertRaises(ValueError):
                Event.parse(dict(VALID,title=title))

    def test_invalid_output_and_oversize_notice(self):
        for text in ('{"title":"软件工程"}', '[]', '{"result":true}', 'not-json'):
            with self.subTest(text=text), self.assertRaises(ValueError):
                suggest("补课通知",lambda _:text)
        with self.assertRaises(ValueError):
            suggest("课"*4001,lambda _:json.dumps(VALID))

    def test_fake_model_requires_explicit_confirmation(self):
        notice=self.base/"notice.txt"
        notice.write_text("示例补课通知",encoding="utf-8")
        def fake(text):
            self.assertEqual(text,"示例补课通知")
            return json.dumps(VALID)
        self.assertEqual(self.cli("suggest","--file",str(notice),complete=fake,confirm=lambda _:"n")[0],0)
        self.assertEqual(Calendar(self.db).list(),[])
        self.assertEqual(self.cli("suggest","--file",str(notice),complete=fake,confirm=lambda _:"y")[0],0)
        self.assertEqual(Calendar(self.db).list(),[Event.parse(VALID)])

    def test_model_failure_does_not_save(self):
        notice=self.base/"notice.txt"
        notice.write_text("地点还未确定",encoding="utf-8")
        self.assertEqual(self.cli("suggest","--file",str(notice),complete=lambda _:"{}")[0],1)
        self.assertEqual(Calendar(self.db).list(),[])

    def test_edit_requires_confirmation_and_keeps_blank_fields(self):
        notice = self.base / "notice.txt"
        notice.write_text("虚构补课通知", encoding="utf-8")
        reply = iter(("e", "", "", "", "教学楼 B202", "y"))
        status, _ = self.cli("suggest", "--file", str(notice),
                             complete=lambda _:json.dumps(VALID), confirm=lambda _:next(reply))
        self.assertEqual(status, 0)
        self.assertEqual(Calendar(self.db).list(), [Event.parse(dict(VALID,location="教学楼 B202"))])

    def test_invalid_edit_then_cancel_never_saves(self):
        notice = self.base / "notice.txt"
        notice.write_text("虚构补课通知", encoding="utf-8")
        reply = iter(("e", "", "2026-02-30 13:00", "", "", "n"))
        status, output = self.cli("suggest", "--file", str(notice),
                                  complete=lambda _:json.dumps(VALID), confirm=lambda _:next(reply))
        self.assertEqual(status, 0)
        self.assertIn("修改未应用", output)
        self.assertEqual(Calendar(self.db).list(), [])

    def test_missing_time_is_rejected_without_confirmation(self):
        notice = self.base / "notice.txt"
        notice.write_text("虚构补课通知，时间待定", encoding="utf-8")
        def no_confirm(_):
            self.fail("不完整的候选不应进入确认")
        status, _ = self.cli("suggest", "--file", str(notice),
                             complete=lambda _:json.dumps(dict(VALID,start="",end="")), confirm=no_confirm)
        self.assertEqual(status, 1)
        self.assertEqual(Calendar(self.db).list(), [])

    def test_model_transport_response_and_limit(self):
        payload = lambda content: json.dumps({"choices":[{"message":{"content":content}}]}).encode()
        with patch.dict(os.environ, {"CALENDAR_API_URL":"https://example.invalid/chat",
                                    "CALENDAR_MODEL":"test","CALENDAR_API_KEY":"test"}):
            with patch("extractor.urllib.request.build_opener") as build:
                response = build.return_value.open.return_value.__enter__.return_value
                response.read.return_value = payload(json.dumps(VALID))
                self.assertEqual(suggest("虚构通知",request_model), Event.parse(VALID))
                response.read.return_value = payload(None)
                with self.assertRaises(ModelError):
                    request_model("虚构通知")
                response.read.return_value = b"x" * (MAX_RESPONSE_BYTES + 1)
                with self.assertRaises(ModelError):
                    request_model("虚构通知")

    def test_loopback_model_needs_no_key_and_sends_no_authorization(self):
        settings = {"CALENDAR_API_URL": "http://127.0.0.1:11434/v1/chat/completions",
                    "CALENDAR_MODEL": "qwen2.5:1.5b", "CALENDAR_API_KEY": "existing-cloud-key"}
        payload = {"choices": [{"message": {"content": json.dumps(VALID)}}]}
        with patch.dict(os.environ, settings), patch("extractor.urllib.request.build_opener") as build:
            opener = build.return_value
            opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(payload).encode()
            self.assertEqual(suggest("虚构通知", request_model), Event.parse(VALID))
            request = opener.open.call_args.args[0]
            self.assertIsNone(request.get_header("Authorization"))
            self.assertEqual(build.call_args.args[1].proxies, {})
            os.environ["CALENDAR_API_KEY"] = ""
            self.assertEqual(suggest("虚构通知", request_model), Event.parse(VALID))

    def test_cloud_requires_key_and_disallows_plain_http(self):
        settings = {"CALENDAR_API_URL": "https://example.invalid/chat",
                    "CALENDAR_MODEL": "test", "CALENDAR_API_KEY": ""}
        with patch.dict(os.environ, settings), patch("extractor.urllib.request.build_opener") as build:
            with self.assertRaisesRegex(ModelError, "密钥"):
                request_model("虚构通知")
            os.environ["CALENDAR_API_URL"] = "http://example.invalid/chat"
            with self.assertRaisesRegex(ModelError, "HTTPS"):
                request_model("虚构通知")
            build.assert_not_called()

    def test_screenshot_transport_validates_type_and_preserves_confirmation(self):
        source = self.base / "notice.png"
        settings = {"url": "https://example.invalid/v1/chat/completions", "model": "vision", "key": "test"}
        with patch("extractor.urllib.request.build_opener") as build:
            source.write_bytes(b"not an image")
            with self.assertRaisesRegex(ModelError, "PNG 或 JPEG"):
                suggest_screenshot(source, **settings)
            build.assert_not_called()

            source.write_bytes(b"\x89PNG\r\n\x1a\n")
            opener = build.return_value
            response = opener.open.return_value.__enter__.return_value
            response.read.return_value = json.dumps(
                {"choices": [{"message": {"content": json.dumps(VALID)}}]}
            ).encode()
            self.assertEqual(suggest_screenshot(source, **settings), Event.parse(VALID))
            request = opener.open.call_args.args[0]
            image = json.loads(request.data)["messages"][1]["content"][1]
            self.assertEqual(image, {
                "type": "image_url", "image_url": {"url": "data:image/png;base64,iVBORw0KGgo="},
            })
            self.assertEqual(request.get_header("Authorization"), "Bearer test")
            self.assertEqual(Calendar(self.db).list(), [])

    def test_ics_export_and_no_overwrite(self):
        event=Event.parse(dict(VALID,title="课"*60+";A"))
        Calendar(self.db).add(event)
        out=self.base/"example.ics"
        self.assertEqual(self.cli("export",str(out))[0],0)
        content=out.read_bytes()
        self.assertIn(b"DTSTART:20261225T060000Z\r\n",content)
        self.assertTrue(all(len(line)<=75 for line in content.split(b"\r\n")))
        self.assertEqual(self.cli("export",str(out))[0],1)
        self.assertEqual(out.read_bytes(),content)

    def png_size(self, target):
        with Image.open(target) as picture:
            self.assertEqual(picture.format, "PNG")
            size = picture.size
            picture.verify()
        return size

    def export_from(self, window, command, target, extension):
        with patch("desktop.filedialog.asksaveasfilename", return_value=str(target)) as choose_path:
            with patch("desktop.messagebox.showerror") as error:
                with patch.object(window, "choose_export",
                                  side_effect=lambda rows, name: window.write_export(rows, name, extension)):
                    command()
        choose_path.assert_called_once()
        error.assert_not_called()
        self.assertTrue(target.is_file())

    def make_window(self):
        window = CalendarWindow.__new__(CalendarWindow)
        window.root = None
        window.calendar = Calendar(self.db)
        window.status = Mock()
        window.show_workspace = Mock()
        window.current_event = Mock(return_value=Event.parse(VALID))
        return window

    @unittest.skipUnless(PNG_READY, "PNG export requires Pillow and Windows Chinese fonts")
    def test_candidate_can_export_png_without_being_saved(self):
        window = self.make_window()
        target = self.base / "candidate.png"
        self.export_from(window, window.download_candidate, target, "png")
        width, height = self.png_size(target)
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)
        self.assertEqual(window.calendar.list(), [])

    @unittest.skipUnless(PNG_READY, "PNG export requires Pillow and Windows Chinese fonts")
    def test_saved_list_png_contains_space_for_both_rows(self):
        window = self.make_window()
        window.calendar.add(Event.parse(VALID))
        first = self.base / "one.png"
        self.export_from(window, window.export, first, "png")

        window.calendar.add(Event.parse(dict(VALID, title="项目实践")))
        both = self.base / "both.png"
        self.export_from(window, window.export, both, "png")
        w1, h1 = self.png_size(first)
        w2, h2 = self.png_size(both)
        self.assertEqual(w1, w2)
        self.assertGreater(h2, h1)
        self.assertEqual(len(window.calendar.list()), 2)

    def test_candidate_can_export_ics_without_being_saved(self):
        window = self.make_window()
        target = self.base / "candidate.ics"
        self.export_from(window, window.download_candidate, target, "ics")
        body = target.read_text(encoding="utf-8")
        self.assertEqual(body.count("BEGIN:VEVENT"), 1)
        self.assertIn("SUMMARY:软件工程", body)
        self.assertEqual(window.calendar.list(), [])

    def test_cloud_screenshot_requires_confirmation_before_extraction(self):
        window = self.make_window()
        window.use_cloud = True
        window.start_extraction = Mock()
        window.request_settings = Mock(return_value={})
        screenshot = self.base / "notice.png"

        with patch("desktop.filedialog.askopenfilename", return_value=str(screenshot)):
            with patch("desktop.messagebox.askyesno", side_effect=[False, True]) as confirm:
                window.extract_screenshot()
                window.start_extraction.assert_not_called()
                window.request_settings.assert_not_called()
                window.extract_screenshot()

        self.assertEqual(confirm.call_count, 2)
        window.start_extraction.assert_called_once()
        self.assertEqual(window.start_extraction.call_args.args[1], screenshot)
