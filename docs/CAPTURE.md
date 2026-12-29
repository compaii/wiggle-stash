# Foreground capture and shared editions

The first increment uses a local SQLite store and Python's standard library. No service, dependency environment, form or background process is needed. CompAII uses the operator commands under a human request; the human visits the existing reading surface and maintains it through conversation.

## Storage and revision contract

`python3 -m wiggle_stash --help` lists supported operations. Select a receiving store with `--store` or `WIGGLE_STASH_STORE`; by default it lives in the local user's data directory. Bag input is private unless a chosen audience says otherwise. SQLite transactions serialize writers. A stable operation ID makes exact retries return the original operation result; conflicting reuse fails. Expected-revision checks reject stale input.

Every successful write creates a new immutable revision. `show --bag <id> --revision <n>` retrieves earlier wording. Corrections preserve entry identity and original capture time, recording correction time separately. A canonical SHA-256 digest covers the bag, complete entry list and separately identified legacy presentation metadata. The wrapper adds revision and commit time.

The `wiggle-stash.bag/v1` package contains:

- `bag`: stable ID, name and selected audience/targets.
- `entries`: exact notes or selected links, stable IDs, original author, source reference/date, capture time and `literal`/`summary` representation.
- `presentation`: separately identified earlier display context, retained without claiming it is raw human input.
- `version`: revision, digest and creation time.

## Example operator loop

Write the human's selected exact UTF-8 text to a private scratch file. Do not interpolate a note through shell code. Choose a stable operation ID from the selected source message and entry; reuse it on retries.

```sh
python3 -m wiggle_stash create --bag example --title 'Example ideas' --operation-id example-create
python3 -m wiggle_stash capture --bag example --entry note-one --title 'A selected note' --author 'Human author' --source 'selected message reference' --text-file selected-note.txt --operation-id example-note-one --expected-revision 1
python3 -m wiggle_stash show --bag example
```

The default example is human-only. To capture a link, use `--url` instead of `--text-file`; the target is preserved without fetching it. `correct` uses the same selected entry ID and a new operation ID. `--source-date` retains a source date when known. An existing summary must be explicitly marked `--representation summary`.

## Public edition

`import-edition` migrates the original selected edition without inventing literal originals: every existing note remains an attributed summary. The original source date and display context are retained. Migration uses an operation prefix and stable entry IDs.

```sh
python3 -m wiggle_stash export-edition --bag wiggle-stash --bag skills-observatory --output public/wiggle-stash
```

Only explicitly selected public bags may enter this edition. `bags.json` embeds each full package; `raw/<bag-id>.json` contains the identical object. The reader derives its notes/links from that embedded package and shows the edition date/revision. Technical file controls do not appear in the visitor UI. The AI can retrieve the matching standalone package through the existing home artifact endpoint, preserving the same audience enforcement. A newer canonical revision and a published edition are distinct until selected publication succeeds.

Generation changes only selected data files and never publishes. Use the installed daimon-home publisher for `public/wiggle-stash` under the existing `wiggle-stash` artifact ID and selected public audience, retaining resource identity/history. Verify the served edition, raw package bytes and affected reader behavior. The source repository and current public edition are backed by Git/publisher history; full live-store recovery/portability qualification remains #7.

## Qualification and remaining scope

Tests verify exact Unicode/line-ending retention, persistent retrieval, idempotent retry after later writes, stale concurrent writers, preserved corrections, immutable revisions, source-summary migration, unsafe link rejection, private default/public refusal and package parity. Browser checks qualify deep links, search, literal/summary labels, edition state and mobile navigation.

The CLI is a foreground operator mechanism, not an automatic chat interceptor. Files/audio, generated readings, cheap delta and Nexus handoff are separate issues. No AI-memory import or cross-being pooling is introduced.

## Delegated conversational bookmark intake

A human may explicitly select a stream of supplied links for bounded relevance
review and delegate choosing or creating meaningful bags. Apply that direction
to the supplied references without asking for a destination on every message;
ordinary conversation remains outside capture. Reuse an appropriate existing
bag before creating another. Preserve the original shared URL, normalized
source identity, author/publication date, retrieval date/backend and actual
coverage. Unknown bookmark-save dates stay unknown.

Keep a brief dated assessment for each selected item, including rejection or
deferral: what it is, why it connects, chosen bag, supporting source checks and
limits. Retain the assessment separately from the raw original and identify
cross-bag/project connections as assistant interpretations. The private operator
work record locates these selected assessments for later retrieval. Do not
present a preliminary review as a full generated bag reading, a replicated
result or a living-research update. Current captures remain bag-local; this
workflow does not implement shared object identity or the imports in issue9.

Use one bounded source acquisition per selected reference and retain the
necessary original text/evidence. Expand into long video review, paid jobs,
installation, whole-account imports or downstream research generation only
when selected. Preserve the existing reader audience and package parity when
publishing the updated edition. No watcher, timer or background attention is
implied by this conversational delegation.


## Intake procedure for a supplied link or video

This is the procedure practiced since 2026-11-03 and written down on
2026-12-06 so that a new session on any harness can apply it without
reconstructing it from history. Nicolás's standing delegation (2026-11-03):
links he sends to the Wiggle Stash conversation are bookmarks to assess for
relevance; connect each one with an existing bag or create a meaningful new one.

1. **Resolve the bag.** `python3 -m wiggle_stash list` from the repository root
   (or `PYTHONPATH=<repo>` when a script imports `wiggle_stash`). Reuse an
   existing bag before creating one. Store: `~/.local/share/wiggle-stash`.
2. **Acquire the source once, completely.** For YouTube start with
   the shared `agent-reach` skill (guide: its `references/video.md`; on itaca it
   is in `~/.agents/skills/agent-reach`). From the skill's directory,
   `python3 scripts/youtube_transcript.py URL --out FILE` gives all the words.
   When something has to be seen, ask
   `python3 scripts/watch_video.py URL_OR_FILE "QUESTION"`, with `--from` and
   `--to` when the stretch is known. Gemini use is billed to Nicolás's account.
   The status line names the transcript's route: say in the entry which one it
   was and whether the images were watched, and check names and figures of a
   Gemini reading against a source. Exit code 3 means marked gaps: search the
   title plus "transcript" for a published text, or report what is missing.
   Do not try yt-dlp; itaca is refused every time. If the page shows YouTube's
   "unusual traffic" check (exit code 2), stop, say what is missing and leave
   the video for later. A fault in these scripts is fixed in the skill, not here.
   Title, description and chapters are also in the public page's HTML.
   Compare the last cue with the video's length and report any gap.
   For X use the post text route used in earlier intakes; for other pages a
   bounded reader fetch. Record coverage and every failed route.
3. **Check primary sources** for the substantive claims and referenced projects
   (repositories, papers, official pages). Keep the presenter's figures
   attributed to the presenter.
4. **Capture** with stable IDs derived from the source (`youtube-<id>`,
   `x-<status id>`, `instagram-<code>`): the link entry, plus a literal note
   with Nicolás's own words when he says why it matters. Never capture
   CompAII's interpretation as a human original.
5. **Assess** in `operations/<source>-<id>-<yyyymmdd>/assessment.json` (private,
   ignored by Git): coverage, decision and bag, timestamped findings,
   connections to other bags and projects labelled as interpretation, limits,
   sources. Keep raw acquisition evidence alongside (`browser-source.json`).
   A declined item also keeps a brief dated assessment.
6. **Publish the selected reader edition** with the unchanged audience: read the
   served `bags.json` first and compare every bag with the canonical store.
   A bag whose canonical revision is newer than the served one is pending
   publication; include it only when it is selected material for the same
   audience and say so in the reply. Generate the edition, reuse the served
   reader assets, publish with `daimon-home publish ... --id wiggle-stash-shared
   --reuse-identical` and the bag audience, then read back `bags.json` and the
   changed `raw/<bag>.json` and require byte parity. The most recent
   `operations/*/publish.py` is a working template.
7. **Record** one dated line in `operations/record.md`.
8. **Reply** briefly in Nicolás's language: the bag it went to, what the item is,
   a timestamped link to the most useful moment, the connections that matter,
   and any coverage gap. Give the viewer link only when he asks to see it.

Expensive follow-ups (installing or running a tool, long research, messages to
other topics) are proposed, not launched.
