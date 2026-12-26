#!/usr/bin/env python3
"""Read a YouTube transcript from the page itself; downloads no video or audio.

Use this first on itaca: yt-dlp is refused there with a bot check. It uses the
connected WebBridge browser, opens one tab of its own and closes it. Load a video
once and keep the output: repeated loads made YouTube answer with its "unusual
traffic" page (2026-12-26). On that page this stops; do not retry in a loop.

    python3 tools/youtube_transcript.py URL_OR_ID [--out FILE]

Prints "[m:ss] text" lines. The status line on stderr compares the last cue with
the video's length, so a cut transcript is visible. Exit code 1: no transcript;
2: YouTube is checking the traffic, leave it for later.
"""
import argparse
import json
import re
import sys
import time
import urllib.request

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


def seconds(clock):
    return sum(int(n) * 60**i for i, n in enumerate(reversed(clock.split(":"))))


def parse(raw):
    """Rendered cue -> (clock, text); the page adds a spoken-time line such as '4 seconds'."""
    lines = [part.strip() for part in raw.split("\n") if part.strip()]
    if not lines or not re.fullmatch(r"\d+(:\d\d)+", lines[0]):
        return None
    rest = lines[1:]
    if len(rest) > 1 and re.fullmatch(r"(\d+ [^\W\d]+(, | y | and )?)+", rest[0]):
        rest = rest[1:]
    return lines[0], " ".join(rest)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("video")
    parser.add_argument("--out")
    args = parser.parse_args(argv)
    found = re.search(r"(?:v=|youtu\.be/|shorts/|live/|^)([\w-]{11})(?:$|[?&#/])", args.video)
    if not found:
        parser.error("no video id in " + args.video)
    video = found.group(1)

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
    text = "\n".join(f"[{clock}] {line}" for clock, line in cues) + "\n"
    if args.out:
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(text)
    else:
        print(text, end="")
    print(f"{page['title']}: {len(cues)} cues, last at {seconds(cues[-1][0])}s of {page['seconds']}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
