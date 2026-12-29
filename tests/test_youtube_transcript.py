import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
import urllib.error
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
                code = tool.main(["https://youtu.be/-2Iph3gm4kI?si=x", "--via", "page"])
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


class GeminiTest(unittest.TestCase):
    """A 1300-second video, answered part by part as the API does."""

    def run_tool(self, answer, *more):
        sent, out, err = [], io.StringIO(), io.StringIO()

        def service(request, timeout):
            start = int(json.loads(request.data)["input"][1]["processing"]["start_offset"][:-1])
            sent.append((start, request.get_header("X-goog-api-key"), "SECRET" in request.full_url))
            if start >= 1300:
                raise urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b"the media data is empty, corrupted, or malformed"))
            text = answer(start, sum(s[0] == start for s in sent))
            if text == "refused":
                raise urllib.error.HTTPError("u", 400, "bad", {}, io.BytesIO(b'{"code":"recitation"}'))
            reply = {"status": "completed",
                     "usage": {"input_tokens_by_modality": [{"modality": "video", "tokens": 25 * min(600, 1300 - start)},
                                                            {"modality": "text", "tokens": 43}]},
                     "steps": [{"type": "thought"}, {"type": "model_output", "content": [
                         {"type": "text", "text": text}]}]}
            return io.BytesIO(json.dumps(reply).encode())

        with tempfile.NamedTemporaryFile("w") as key:
            key.write("SECRET\n")
            key.flush()
            with mock.patch.dict("os.environ", GEMINI_API_KEY_FILE=key.name):
                with mock.patch.object(tool.urllib.request, "urlopen", service):
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = tool.main(["https://youtu.be/-2Iph3gm4kI", "--via", "gemini", *more])
        return code, out.getvalue(), err.getvalue(), sent

    def test_joins_the_parts_in_order_with_times_from_the_videos_start(self):
        # The second part counts from its own start, the others from the video's.
        texts = {0: "[00:01] one", 600: "[00:02] two", 1200: "[21:30] three"}
        code, out, err, sent = self.run_tool(lambda start, _: texts[start])
        self.assertEqual((code, out), (0, "[0:01] one\n[10:02] two\n[21:30] three\n"))
        self.assertIn("last at 1290s of 1300s", err)
        self.assertTrue(all(key == "SECRET" and not in_url for _, key, in_url in sent))

    def test_a_part_that_fails_is_asked_once_more_then_marked_as_missing(self):
        loop = "\n".join(f"[10:{n:02}] again" for n in range(12))
        for bad in ("refused", "[10:00] a\n[99:00] b", loop):
            with self.subTest(bad[:20]):
                right = lambda start: f"[{start // 60}:00] a"
                code, out, _, sent = self.run_tool(lambda s, turn: bad if s == 600 and turn == 1 else right(s))
                self.assertEqual((code, out), (0, "[0:00] a\n[10:00] a\n[20:00] a\n"))
                code, out, err, sent = self.run_tool(lambda s, _: bad if s == 600 else right(s))
                self.assertEqual((code, [s[0] for s in sent].count(600)), (3, 2))
                self.assertIn("[10:00] [MISSING until 20:00", out)
                self.assertTrue(out.endswith("[20:00] a\n"))
                self.assertIn("MISSING from 10:00", err)

    def test_without_a_key_it_goes_on_to_the_page(self):
        browser, err = Browser("clicked", ["0:01\nhello"]), io.StringIO()
        with mock.patch.dict("os.environ", GEMINI_API_KEY_FILE="/nonexistent"), mock.patch.object(tool, "PAUSE", 0):
            with mock.patch.object(tool.urllib.request, "urlopen", browser):
                with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(err):
                    self.assertEqual(tool.main(["https://youtu.be/-2Iph3gm4kI"]), 0)
        self.assertEqual(out.getvalue(), "[0:01] hello\n")


if __name__ == "__main__":
    unittest.main()
