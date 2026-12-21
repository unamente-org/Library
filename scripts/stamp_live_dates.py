#!/usr/bin/env python3
"""live_updated_on: the day a page's content last reached the live library (main).

Rule (Verus, 4 December 2026, handoff 2050): set from evidence only, never guessed.

  python3 scripts/stamp_live_dates.py            stamp: every entry file whose content differs
                                                  from origin/main gets today's date (Pacific).
                                                  Run on the `live` branch before pushing to main.
  python3 scripts/stamp_live_dates.py --check    exit 1 if a changed file was not stamped
                                                  (called by check_entries.py).
  python3 scripts/stamp_live_dates.py --backfill set every file from main's own history.

"Content" means the file with the live_updated_on line, the safety markers and front-matter
comments removed,
so adding a marker or the date itself never counts as a change.

Backfill walks main's first-parent history, so the date is the day a change reached main,
not the day it was first written on the preview. The library went live at commit 0813a61
(22 November 2026); up to and including that commit the live page was on Squarespace and
changes were syncs from it, so for a file whose last change is that old the imported
Squarespace date (updatedOn) is kept, or left unset if there is none.
"""
import re, subprocess, sys
from datetime import datetime
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")
GO_LIVE = "0813a61"   # "Go-live, step 5", 22 November 2026 10:01 Pacific
BASE = "origin/main"
FILE_RE = re.compile(r"^content/entries/[^/]+/index\.[a-z]{2}\.md$")
DATE_LINE = re.compile(r'(?m)^live_updated_on:.*\n?')
MARKER = re.compile(r'(?m)^\{\{<\s*/?(?:safety|build)\b[^>]*>\}\}[ \t]*\n?')   # build markers added 21 December 2026


def git(*a, check=True):
    r = subprocess.run(["git", *a], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(r.stderr)
    return r.stdout


COMMENT = re.compile(r'(?m)^#[^\n]*\n?')


def norm(text):
    """Content as a reader sees it: no date line, no safety markers, no front-matter comments."""
    if text is None:
        return None
    if text.startswith("---"):
        head, sep, body = text[3:].partition("\n---")
        text = "---" + COMMENT.sub("", head) + sep + body
    return MARKER.sub("", DATE_LINE.sub("", text))


def show(rev, path):
    r = subprocess.run(["git", "show", f"{rev}:{path}"], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def entry_files(rev=None):
    if rev:
        names = git("ls-tree", "-r", "--name-only", rev, "content/entries").split()
    else:   # the files on disk, so new, not yet tracked pages count too
        import glob
        names = glob.glob("content/entries/*/index.*.md")
    return sorted(n for n in names if FILE_RE.match(n))


def current_value(text):
    m = re.search(r'(?m)^live_updated_on:\s*"?([0-9-]*)"?', text)
    return m.group(1) if m else None


def set_value(path, day):
    text = open(path, encoding="utf-8").read()
    line = f'live_updated_on: "{day}"' if day else 'live_updated_on: ""'
    if re.search(r'(?m)^live_updated_on:', text):
        new = re.sub(r'(?m)^live_updated_on:.*$', line, text, count=1)
    else:
        # insert after published_on, or as the last front-matter line
        if re.search(r'(?m)^published_on:.*$', text):
            new = re.sub(r'(?m)^(published_on:.*)$', r'\1\n' + line, text, count=1)
        else:
            head, rest = text.split("\n---", 1)
            new = head + "\n" + line + "\n---" + rest
    if new != text:
        open(path, "w", encoding="utf-8").write(new)
        return True
    return False


def changed_files():
    out = []
    for f in entry_files():
        if norm(open(f, encoding="utf-8").read()) != norm(show(BASE, f)):
            out.append(f)
    return out


def today():
    return datetime.now(PACIFIC).date().isoformat()


def stamp(check_only=False):
    day, bad = today(), []
    for f in changed_files():
        if current_value(open(f, encoding="utf-8").read()) != day:
            bad.append(f) if check_only else set_value(f, day)
            if not check_only:
                print(f"stamped {day}  {f}")
    if check_only and bad:
        print("live_updated_on: these pages change what is live but their date is not today "
              f"({day}). Run python3 scripts/stamp_live_dates.py and commit:")
        for f in bad:
            print("   ", f)
        return 1
    return 0


def backfill():
    revs = git("rev-list", "--first-parent", "--reverse", BASE).split()
    last = {}     # file -> (day, rev) of the last first-parent commit that changed its content
    prev = {}
    for rev in revs:
        files = [n for n in git("diff-tree", "--no-commit-id", "-r", "--name-only", "-m",
                                "--first-parent", rev).split() if FILE_RE.match(n)]
        day = datetime.fromtimestamp(int(git("log", "-1", "--format=%ct", rev)), PACIFIC).date().isoformat()
        for f in set(files):
            n = norm(show(rev, f))
            if n is not None and n != prev.get(f):
                last[f] = (day, rev[:7])
            prev[f] = n
    got, kept, unset = [], [], []
    for f in entry_files(BASE):
        if f not in last or not __import__("os").path.exists(f):
            continue
        day, rev = last[f]
        if subprocess.run(["git", "merge-base", "--is-ancestor", rev, GO_LIVE]).returncode:
            set_value(f, day); got.append((f, day, rev))
        else:
            imported = current_value(open(f, encoding="utf-8").read())
            (kept if imported else unset).append((f, imported or "", rev))
    return got, kept, unset


if __name__ == "__main__":
    if "--backfill" in sys.argv:
        got, kept, unset = backfill()
        for label, rows in (("from git", got), ("kept Squarespace date", kept), ("unset", unset)):
            print(f"== {label}: {len(rows)}")
            for f, d, r in rows:
                print(f"   {d or '-':10} {r}  {f}")
    else:
        sys.exit(stamp(check_only="--check" in sys.argv))
