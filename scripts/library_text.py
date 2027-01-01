#!/usr/bin/env python3
"""Plain-text copy of the live English library, for outside helpers (Verus, handoffs/2027-01-01_0745, part 2).

Tool only: it reads entry files from a git ref (default origin/main, the live site) and writes
.md files to an output folder. It changes no page and uploads nothing; the files go to Drive
"External AI communication" / "Library text (live)" by hand or by a helper's Drive tool.

Each part file starts with the commit and its time, then one block per live English entry:
TITLE, ADDRESS, LIVE_UPDATED_ON, LANE/TRUST, then the body. Safety and build box markers are
taken out, so those boxes read as plain paragraphs (said at the top of each file). Nothing from
the preview: run it against origin/main only.

Usage: python3 scripts/library_text.py [--ref origin/main] [--out DIR] [--max-bytes 60000]
"""
import argparse
import os
import datetime
import re
import subprocess
import sys

import yaml

BASE = "https://library.unamente.org"
MARKER = re.compile(r"^\s*\{\{<\s*/?\s*(safety|build)\s*>\}\}\s*$", re.M)


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


def entries(ref):
    names = git("ls-tree", "-r", "--name-only", ref, "content/entries").splitlines()
    for path in sorted(n for n in names if n.endswith("/index.en.md")):
        text = git("show", f"{ref}:{path}")
        m = re.match(r"^---\n(.*?)\n---\n?(.*)$", text, re.S)
        if not m:
            sys.exit(f"no front matter: {path}")
        fm, body = yaml.safe_load(m.group(1)) or {}, m.group(2)
        if fm.get("draft") or fm.get("status") != "published":
            continue
        body = re.sub(r"\n{3,}", "\n\n", MARKER.sub("", body)).strip()
        lane = ", ".join(fm.get("lane") or []) or "none"
        trust = ", ".join(fm.get("trust") or []) or "none"
        yield (
            f"TITLE: {fm.get('title', '')}\n"
            f"ADDRESS: {BASE}{fm.get('url', '')}\n"
            f"LIVE_UPDATED_ON: {fm.get('live_updated_on', '')}\n"
            f"LANE/TRUST: {lane} / {trust}\n\n{body}\n"
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", default="origin/main")
    ap.add_argument("--out", default="library-text")
    ap.add_argument("--max-bytes", type=int, default=60000)
    a = ap.parse_args()

    sha = git("rev-parse", "--short", a.ref).strip()
    when = git("show", "-s", "--format=%cI", a.ref).strip()
    day = datetime.date.today().isoformat()
    blocks = list(entries(a.ref))

    parts, cur = [], ""
    for b in blocks:
        b = b + "\n---\n\n"
        if cur and len((cur + b).encode()) > a.max_bytes - 1000:
            parts.append(cur)
            cur = ""
        cur += b
    if cur:
        parts.append(cur)

    os.makedirs(a.out, exist_ok=True)
    n = len(parts)
    for i, p in enumerate(parts, 1):
        head = (
            f"UnaMente library, live English entries, from main at {sha} ({when}). Part {i} of {n}.\n"
            f"{len(blocks)} entries in all. Safety and build boxes are shown as plain paragraphs.\n"
            f"Only what is already public at {BASE}. Check LIVE_UPDATED_ON against the live page.\n\n---\n\n"
        )
        name = f"{a.out}/UnaMente_LibraryText_Live_Part{i}of{n}_{day}.md"
        with open(name, "w", encoding="utf-8") as fh:
            fh.write(head + p)
        print(name, len((head + p).encode()), "bytes")


if __name__ == "__main__":
    main()
