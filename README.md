# Atlas Fetch — architecture reference (new demo code)

## What this is, and what it is not

This repository demonstrates the **architecture and techniques** behind a private
video-download-manager project I built on top of a third-party browser extension,
without publishing any of that private project's real code, data, or any
third-party extension's files.

**Every file in this repository is newly written for this portfolio.** It is not
extracted, copied, or lightly modified from the private project. It uses synthetic
test data and a generic media use case throughout. Nothing here was part of, or
derived from, the original private implementation.

I am making this choice deliberately, for two reasons:
1. The private project's real code is shaped around a specific, non-generic content
   domain that isn't appropriate to showcase publicly.
2. The private project modifies a third-party browser extension whose licence and
   redistribution terms I have not cleared for publication, even for the parts I
   wrote myself, since they are not cleanly separable from the original extension's
   files in the real implementation.

## What the real project actually did (described, not shown)
- Automated a Chromium-based browser via the DevTools Protocol to drive an existing
  browser extension's UI programmatically, rather than reimplementing its detection
  logic.
- Ran a durable local download queue as a separate process from the browser, so
  downloads survive a browser restart.
- Used exact full-content SHA-256 hashing to detect true duplicate downloads, and a
  separate, conservative "worth reviewing" signal (similar duration and size) for
  near-duplicates that a hash cannot catch (e.g. a re-encoded copy) — paired with an
  offline, format-aware perceptual comparison step (using `ffmpeg`) for cases the
  queue alone couldn't resolve. That `ffmpeg`-based comparison step is not
  reimplemented here; it is a well-known technique (frame sampling + perceptual hash
  comparison) and not something specific to the private project.
- Supported pause/resume and bounded automatic retry so a flaky connection didn't
  require restarting a large download from zero or retrying a permanently broken
  source forever.

## What's actually in this repository
| File | What it demonstrates |
|---|---|
| `fetch_reference/download_queue.py` | A durable, JSON-file-backed job queue with an explicit state machine (`queued → downloading → {complete, failed, skipped, review}`), atomic persistence (write-then-rename, so a crash mid-write can't corrupt the file), pause/resume with progress retained, and a bounded retry count. |
| `fetch_reference/dedup.py` | Exact duplicate detection via chunked full-content SHA-256 (never loads a whole large file into memory at once), plus a separate, explicitly conservative "candidate for review" filter based on duration/size similarity — which never claims two files *are* duplicates, only that they're worth a closer look. |
| `fetch_reference/tests/` | 17 tests, all against synthetic in-memory/temp-file data, covering the state machine's valid and invalid transitions, persistence across reload, retry exhaustion, and the dedup module's hash stability and review-candidate logic. |

## Running the tests
```
python3 -m unittest discover -s fetch_reference/tests -p 'test_*.py'
```
All 17 tests pass with only the Python standard library — no external dependencies.

## Licence and attribution
This repository's code is original, written for this portfolio, under the licence
in `LICENSE`. It does not include, bundle, or redistribute any third-party browser
extension or its assets. The browser-automation technique it describes (driving an
existing extension via the Chrome DevTools Protocol) is a standard, documented
approach, not something invented by this project.
