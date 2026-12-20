import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from calendar_model import Event
from extractor import suggest
from ics import export
from main import main
from storage import Calendar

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
