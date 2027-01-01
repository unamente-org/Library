#!/usr/bin/env python3
"""Check every entry file before it is published.

Reports, for each entry: a missing id or status, a status outside the agreed
set, a trust tier on an unverified submission, sources without a URL, and
place fields left blank instead of "not stated". It changes nothing; it only
lists problems, so a person decides what to do. Run: python3 scripts/check_entries.py
"""
import pathlib, re, sys

STATUSES = {"draft", "in-review", "published", "unverified-submission"}
root = pathlib.Path(__file__).resolve().parent.parent / "content" / "entries"
problems = 0

def field(front, name):
    m = re.search(rf"^{name}:\s*(.*)$", front, re.M)
    return None if m is None else m.group(1).strip().strip('"')

for f in sorted(root.glob("*/index.*.md")):
    text = f.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n", text, re.S)
    rel = f.relative_to(root.parent.parent)
    if not m:
        print(f"{rel}: no front matter"); problems += 1; continue
    front = m.group(1)
    issues = []
    if not field(front, "id"): issues.append("no id")
    status = field(front, "status")
    if status not in STATUSES: issues.append(f"status {status!r} is not one of {sorted(STATUSES)}")
    trust = field(front, "trust")
    if status == "unverified-submission" and trust not in (None, "[]", ""):
        issues.append("unverified submission must not carry a trust tier")
    for block in re.findall(r"- label:.*?(?=\n  - label:|\n[a-z_]+:|\Z)", front, re.S):
        if not re.search(r"url:\s*\S", block): issues.append("a source has no url")
    for key in ("country", "region", "climate"):
        v = re.search(rf"^\s+{key}:\s*(.*)$", front, re.M)
        if v is None or v.group(1).strip().strip('"') == "":
            issues.append(f"place {key} is blank (use \"not stated\")")
    for i in issues:
        print(f"{rel}: {i}")
    problems += len(issues)

# Information, not a problem: English entries Verus has not yet marked for the translation rule.
# Unmarked entries count as having safety figures, so none can be published as an unchecked translation.
unmarked = [f.parent.name for f in sorted(root.glob("*/index.en.md"))
            if not re.search(r"^safety_figures:\s*(true|false)\b", f.read_text(encoding="utf-8"), re.M)]
if unmarked:
    print(f"Note: {len(unmarked)} entr{'y' if len(unmarked) == 1 else 'ies'} not yet marked safety_figures: true or false "
          "(treated as true: no unchecked translation can be published).")

# Trust tiers written into text must not drift from the rating (Verus, 4 December 2026, handoff 1954).
# 1. An entry's own facts line ("**Trust tier:** X") must name its front-matter tier.
for f in sorted(root.glob("*/index.en.md")):
    t = f.read_text(encoding="utf-8")
    fm, _, body = t.partition("\n---")
    tr = re.search(r'(?m)^trust:\s*\[?"?(\w+)', fm)
    m = re.search(r"\*\*Trust tier:\*\*\s*(\w+)", body)
    if m and tr and m.group(1) != tr.group(1):
        print(f"{f.parent.name}: the text says Trust tier {m.group(1)} but the entry is rated {tr.group(1)}.")
        problems += 1
# 2. Calling All Minds pages: the header shows the linked entry's tier, so the text must not name one.
#    New or edited pages are refused; pages already live are listed until Alba's fix reaches main.
import subprocess as _sp
cam = pathlib.Path(__file__).resolve().parent.parent / "content" / "calling-all-minds"
for f in sorted(cam.glob("*.md")):
    t = f.read_text(encoding="utf-8")
    if "(trust:" not in t.partition("\n---")[2]:
        continue
    rel = f.relative_to(cam.parent.parent).as_posix()
    live = _sp.run(["git", "show", f"origin/main:{rel}"], capture_output=True, text=True).stdout
    if live != t:
        print(f"{rel}: names a trust tier in its text (\"(trust:\"). Remove it; the page header shows the entry's tier.")
        problems += 1
    else:
        print(f"Note: {rel} still has \"(trust:\" in its text (live; Alba's revision, Verus 1954).")

# live_updated_on must move whenever a page's content differs from what is live (Verus, 4 December 2026, 2050).
import subprocess
_r = subprocess.run([sys.executable, str(pathlib.Path(__file__).with_name("stamp_live_dates.py")), "--check"],
                    capture_output=True, text=True)
_branch = subprocess.run(["git", "rev-parse", "--abbrev-ref", "HEAD"], capture_output=True, text=True).stdout.strip()
if _r.returncode and _branch == "live":          # the branch Cimiento pushes to main from
    print(_r.stdout.rstrip() or _r.stderr.rstrip())
    problems += 1
elif _r.returncode:                                # preview: dated when it reaches main
    print("Note: some pages differ from main; Cimiento stamps live_updated_on when they reach main.")

# Guides (Cimiento, 28 December 2026; Verus 00:57 under handoffs/2026-12-27_2014): a method several entries use, not an entry.
# Each guide has an id and an allowed status, no lane, trust, maturity or category line, and a Sources section once published.
# Every id in an entry's guides: line must be a guide; a published entry may point only to a published guide.
groot = root.parent / "guides"
guides = {}
for f in sorted(groot.glob("*/index.*.md")):
    text = f.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    rel = f.relative_to(root.parent.parent)
    if not m:
        print(f"{rel}: no front matter"); problems += 1; continue
    front, body = m.group(1), m.group(2)
    gid, status = field(front, "id"), field(front, "status")
    issues = []
    if not gid: issues.append("no id")
    if status not in STATUSES: issues.append(f"status {status!r} is not one of {sorted(STATUSES)}")
    for key in ("lane", "trust", "maturity", "category"):
        if re.search(rf"^{key}:", front, re.M): issues.append(f"a guide has no {key} (remove the {key} line)")
    # Part 2 (Verus 00:57: steps in build boxes, warnings in safety boxes, same guard as entries). A guide always goes
    # through the translation guard, so it may not say safety_figures: false; a published English guide needs build boxes.
    if re.search(r"^safety_figures:\s*false\b", front, re.M):
        issues.append("a guide may not say safety_figures: false (its translations always go through the safety and build guard)")
    if status == "published" and f.name == "index.en.md" and not re.search(r"\{\{<\s*build\s*>\}\}", body):
        issues.append("a published guide puts its steps in {{< build >}} boxes; none found")
    if status == "published" and not re.search(r"(?m)^#{2,4} (Sources|Fuentes|Sources|Fontes)\b|^\*\*(Sources|Fuentes|Fontes):?\*\*", body) \
            and not re.search(r"(?m)^sources:\s*\n\s+- ", front):
        issues.append("a published guide needs a Sources section")
    if re.search(r"^drawings_pending:\s*true\b", front, re.M):
        print(f"Note: {rel} says drawings_pending: true (preview only; not for main until its drawings and alt text are in).")
    for i in issues: print(f"{rel}: {i}")
    problems += len(issues)
    if f.name == "index.en.md" and gid: guides[gid] = status
for f in sorted(root.glob("*/index.en.md")):
    front = f.read_text(encoding="utf-8").partition("\n---")[0]
    m = re.search(r"^guides:\s*\[(.*?)\]", front, re.M)
    if not m: continue
    for gid in re.findall(r'"([^"]+)"', m.group(1)):
        if gid not in guides:
            print(f"{f.parent.name}: guides: names {gid!r}, but no English guide has that id."); problems += 1
        elif field(front, "status") == "published" and guides[gid] != "published":
            print(f"{f.parent.name}: points to guide {gid!r}, which is not published yet."); problems += 1

print(f"{problems} problem(s) found." if problems else "All entries pass the checks.")
sys.exit(1 if problems else 0)
