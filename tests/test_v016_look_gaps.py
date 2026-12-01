"""
test_v016_look_gaps.py - looks (themes) by chat, the gap list, copyable text, chat popup rules.

WHY: you asked for several application looks, Forge that learns what it could not do, and text that
     can be selected anywhere. These checks keep those promises when someone edits the page later.
HOW: reads the page and calls the real chat route.
HOW TO IMPROVE: add Playwright screenshots per look.
"""
import json
import re
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from shortsforge.app import router, server   # noqa: E402

PAGE = server.build_page().decode("utf-8")


class Page(unittest.TestCase):
    def test_every_look_has_css_and_a_choice(self):
        for look in ("editor", "glass", "terminal", "paper"):
            self.assertIn(f'html[data-look="{look}"]:root', PAGE)
            self.assertIn(f'<option value="{look}">', PAGE)

    def test_text_can_be_selected(self):
        self.assertRegex(PAGE, r"user-select: text")
        self.assertIn("-webkit-touch-callout: default", PAGE)

    def test_chat_reply_fades_and_history_is_on_focus(self):
        self.assertIn("grayTimer", PAGE)
        self.assertIn("showHist", PAGE)
        self.assertIn("context: window.SF.context()", PAGE)

    def test_no_script_syntax_error_marker(self):
        self.assertEqual(PAGE.count("<script>"), PAGE.count("</script>"))


class Chat(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.state = server.AppState(self.tmp)
        self.httpd = server.make_server(self.state)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def say(self, text):
        req = urllib.request.Request(f"http://127.0.0.1:{self.state.port}/api/chat", method="POST",
                                     data=json.dumps({"text": text}).encode())
        req.add_header("X-Token", self.state.token)
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read())

    def test_look_by_chat(self):
        got = self.say("switch to the glass look")
        self.assertIn({"do": "look", "value": "glass"}, got["ui"])

    def test_unknown_command_is_saved_as_a_gap(self):
        got = self.say("please juggle my timeline backwards")
        self.assertIn("saved it", got["reply"])
        lines = (self.tmp / "_gaps.jsonl").read_text(encoding="utf-8").splitlines()
        self.assertIn("juggle", json.loads(lines[-1])["said"])

    def test_gaps_are_in_the_report(self):
        self.say("please juggle my timeline backwards")
        from shortsforge import report
        self.assertIn("juggle", report.build(self.state))


if __name__ == "__main__":
    unittest.main()
