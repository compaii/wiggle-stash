#!/usr/bin/env python3
"""Read a YouTube transcript; downloads no video or audio.

First route: the Gemini API hears the video by its public URL, through Google's
own service. The audio is asked for in ten-minute parts, a few at a time: in one
piece a long video took minutes and its times drifted after the first hour
(2026-12-29). It is a machine transcript: check names and figures.
The key is read from GEMINI_API_KEY_FILE, or the file this host already has.

Second route, when there is no key or Gemini fails: the captions on the page,
through the connected WebBridge browser. It opens one tab of its own and closes
it. Load a video once and keep the output: repeated loads made YouTube answer
with its "unusual traffic" page (2026-12-26). On that page this stops; do not
retry in a loop. yt-dlp is always refused on itaca.

    python3 tools/youtube_transcript.py URL_OR_ID [--out FILE] [--via gemini|page]

Prints "[m:ss] text" lines. The status line on stderr says the route and
compares the last line with the video's length, so a cut transcript is visible.
Exit code 1: no transcript; 2: YouTube is checking the traffic, leave it;
3: written, with parts missing and marked.
"""
import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

GEMINI = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.5-flash-lite"
KEY_FILE = "~/.config/compaii-telegram/gemini-api.key"
PART = 600  # seconds of video per request
AT_ONCE = 4
AUDIO_TOKENS = 25  # per second of audio (measured 2026-12-29), which gives the length really heard
PROMPT = (
    "Transcribe all the speech in this clip verbatim, in its original language, from beginning to end. "
    "One line per passage, each starting with its [MM:SS] timestamp. No summary, no commentary."
)
PAUSE = 2
ENDPOINT = "http://127.0.0.1:10086/command"
OPEN = """(()=>{if(/unusual traffic|tráfico inusual/i.test(document.body?.innerText||''))return 'traffic check';
document.querySelector('video')?.pause();window.scrollTo(0,500);
document.querySelector('#expand')?.click();
if(document.querySelector('transcript-segment-view-model,ytd-transcript-segment-renderer'))return 'open';
const b=[...document.querySelectorAll('button')].find(x=>/show transcript|mostrar transcripci/i.test(x.innerText+' '+(x.ariaLabel||'')));
b?.click();return b?'clicked':'no button'})()"""
READ = """(()=>{let a=[...document.querySelectorAll('transcript-segment-view-model')];
if(!a.length)a=[...document.querySelectorAll('ytd-transcript-segment-renderer')];
a.at(-1)?.scrollIntoView();
return JSON.stringify({title:document.title,
seconds:Math.round(document.querySelector('#movie_player')?.getDuration?.()||0),
cues:a.map(e=>e.innerText)})})()"""


def seconds(at):
    return sum(int(n) * 60**i for i, n in enumerate(reversed(at.split(":"))))


def parse(raw):
    """Rendered cue -> (clock, text); the page adds a spoken-time line such as '4 seconds'."""
    lines = [part.strip() for part in raw.split("\n") if part.strip()]
    if not lines or not re.fullmatch(r"\d+(:\d\d)+", lines[0]):
        return None
    rest = lines[1:]
    if len(rest) > 1 and re.fullmatch(r"(\d+ [^\W\d]+(, | y | and )?)+", rest[0]):
        rest = rest[1:]
    return lines[0], " ".join(rest)


def clock(total):
    hours, rest = divmod(total, 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60}:{rest % 60:02}"


def hear(video, key, start):
    """One part -> (lines, seconds heard); None when the video ends before it.

    A refused or damaged part is asked for once more, then left as a marked gap.
    """
    for turn in range(2):
        try:
            return ask(video, key, start)
        except Unheard as error:
            why = error
    return [(start, f"[MISSING until {clock(start + PART)}: {why}]")], PART


class Unheard(Exception):
    """This part came back refused or damaged; the others may be fine."""


def ask(video, key, start):
    body = {"model": MODEL, "input": [
        {"type": "text", "text": PROMPT},
        {"type": "video", "uri": "https://www.youtube.com/watch?v=" + video, "processing": {
            "type": "static", "content_layers": ["audio"],
            "start_offset": f"{start}s", "end_offset": f"{start + PART}s"}}]}
    request = urllib.request.Request(
        GEMINI, json.dumps(body).encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        reply = json.loads(urllib.request.urlopen(request, timeout=180).read())
    except urllib.error.HTTPError as error:
        said = error.read()[:300].decode(errors="replace")
        if error.code == 400 and start and "empty, corrupted" in said:
            return None  # what it answers past the end of a YouTube video
        if "recitation" in said:
            raise Unheard("Google's recitation filter refused it") from error
        raise RuntimeError(f"Gemini answered {error.code}: {said}") from error
    if reply.get("status") != "completed":
        raise RuntimeError(f"Gemini left the part at {clock(start)} {reply.get('status')}")
    text = "\n".join(part["text"] for step in reply["steps"] if step["type"] == "model_output"
                     for part in step["content"] if part["type"] == "text")
    lines = [(seconds(at), said.strip()) for at, said in re.findall(r"^\[(\d+(?::\d\d)+)\] *(.*)$", text, re.M)]
    # Times come counted from the video's start or from the part's.
    if lines and lines[0][0] < start:
        lines = [(at + start, said) for at, said in lines]
    if any(not start <= at <= start + PART for at, _ in lines):
        raise Unheard("times outside the part")
    if any(len({said for _, said in lines[i:i + 10]}) == 1 for i in range(len(lines) - 9)):
        raise Unheard("one line repeated in a loop")
    audio = sum(m["tokens"] for m in reply["usage"]["input_tokens_by_modality"] if m["modality"] != "text")
    return lines, min(PART, round(audio / AUDIO_TOKENS))


def from_gemini(video, key):
    """All the parts -> (lines, seconds heard)."""
    lines, start = [], 0
    with ThreadPoolExecutor(AT_ONCE) as pool:
        while True:
            starts = range(start, start + PART * AT_ONCE, PART)
            for at, part in zip(starts, list(pool.map(lambda s: hear(video, key, s), starts))):
                if part is None:
                    return lines, at
                lines += part[0]
                if part[1] < PART - 5:
                    return lines, at + part[1]
            start += PART * AT_ONCE


def write(text, out):
    if out:
        with open(out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--out")
    parser.add_argument("--via", choices=("gemini", "page"), help="use only this route")
    args = parser.parse_args(argv)
    found = re.search(r"(?:v=|youtu\.be/|shorts/|live/|^)([\w-]{11})(?:$|[?&#/])", args.video)
    if not found:
        parser.error("no video id in " + args.video)
    video = found.group(1)
    if args.via != "page":
        try:
            key = Path(os.environ.get("GEMINI_API_KEY_FILE", KEY_FILE)).expanduser().read_text().strip()
            lines, length = from_gemini(video, key)
            if not lines:
                raise RuntimeError("Gemini heard no speech")
        except (OSError, RuntimeError, KeyError, ValueError) as error:
            print(f"no transcript through Gemini: {error}", file=sys.stderr)
            if args.via == "gemini":
                return 1
        else:
            write("".join(f"[{clock(at)}] {said}\n" for at, said in lines), args.out)
            gaps = [clock(at) for at, said in lines if said.startswith("[MISSING until")]
            print(f"{video} through Gemini: {len(lines)} lines, last at {lines[-1][0]}s of {length}s"
                  + (f"; ten minutes MISSING from {', '.join(gaps)}" if gaps else ""), file=sys.stderr)
            return 3 if gaps else 0

    def call(action, **values):
        body = json.dumps({"action": action, "args": values, "session": "youtube-transcript-" + video}).encode()
        request = urllib.request.Request(ENDPOINT, body, {"Content-Type": "application/json"})
        reply = json.loads(urllib.request.urlopen(request, timeout=30).read())
        if not reply.get("ok"):
            raise RuntimeError(f"{action}: {reply.get('error')}")
        return reply["data"]

    page, state = {"cues": []}, ""
    call("navigate", url="https://www.youtube.com/watch?v=" + video, newTab=True, group_title="Transcripción")
    try:
        before = 0
        for _ in range(20):
            time.sleep(PAUSE)
            if not page["cues"]:
                state = call("evaluate", code=OPEN).get("value")
                if state == "traffic check":
                    print("YouTube is checking the traffic; stopped, try later", file=sys.stderr)
                    return 2
            page = json.loads(call("evaluate", code=READ)["value"])
            if page["cues"] and len(page["cues"]) == before:
                break
            before = len(page["cues"])
    finally:
        call("close_tab")
    cues = [cue for cue in map(parse, page["cues"]) if cue]
    if not cues:
        print(f"no transcript ({state}): {page.get('title')}", file=sys.stderr)
        return 1
    text = "\n".join(f"[{at}] {line}" for at, line in cues) + "\n"
    write(text, args.out)
    print(f"{page['title']}: {len(cues)} cues, last at {seconds(cues[-1][0])}s of {page['seconds']}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
