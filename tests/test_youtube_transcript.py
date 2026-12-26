import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path
from unittest import mock

SPEC = importlib.util.spec_from_file_location("youtube_transcript", Path(__file__).parents[1] / "tools/youtube_transcript.py")
tool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(tool)


class Browser:
    """Stands in for WebBridge: a page that shows its cues after the button is clicked."""

    def __init__(self, state, cues=()):
        self.state, self.cues, self.actions, self.clicked = state, list(cues), [], False

    def __call__(self, request, timeout):
        sent = json.loads(request.data)
        self.actions.append(sent["action"])
        value = None
        if sent["args"].get("code") == tool.OPEN:
            value, self.clicked = self.state, True
        elif sent["args"].get("code") == tool.READ:
            value = json.dumps({"title": "T", "seconds": 90, "cues": self.cues if self.clicked else []})
        return io.BytesIO(json.dumps({"ok": True, "data": {"value": value}}).encode())


class TranscriptTest(unittest.TestCase):
    def run_tool(self, browser):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(tool, "PAUSE", 0), mock.patch.object(tool.urllib.request, "urlopen", browser):
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = tool.main(["https://youtu.be/-2Iph3gm4kI?si=x"])
        return code, out.getvalue(), err.getvalue()

    def test_reads_cues_once_and_closes_its_tab(self):
        browser = Browser("clicked", ["0:01\n1 second\n[music]", "1:04\n1 minute, 4 seconds\nhello\nthere"])
        code, out, err = self.run_tool(browser)
        self.assertEqual((code, out), (0, "[0:01] [music]\n[1:04] hello there\n"))
        self.assertIn("last at 64s of 90s", err)
        self.assertEqual((browser.actions.count("navigate"), browser.actions[-1]), (1, "close_tab"))

    def test_stops_at_the_traffic_check_without_retrying(self):
        browser = Browser("traffic check")
        self.assertEqual(self.run_tool(browser)[0], 2)
        self.assertEqual(browser.actions, ["navigate", "evaluate", "close_tab"])

    def test_spoken_text_that_looks_like_a_time_is_kept(self):
        self.assertEqual(tool.parse("0:05\n5 seconds"), ("0:05", "5 seconds"))


if __name__ == "__main__":
    unittest.main()
