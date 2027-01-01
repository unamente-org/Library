#!/usr/bin/env python3
"""Test the outside source addresses in the English entries, politely, and write a table.

Asked for by Verus (handoffs/2027-01-01_0745_to-Cimiento_from-Verus_...). It changes no page.

  python3 scripts/check_links.py --out reports/link-check/2027-01-01
      Every outside address in content/entries/*/index.en.md, once each, one try each,
      a few seconds apart. Writes <out>.csv and <out>.md.
  python3 scripts/check_links.py --recheck reports/link-check/2027-01-01.csv --out reports/link-check/2027-01-02-recheck
      Tries again, once, only the addresses that did not open in that table (the second try, a day later).

Boxes:
  opens    the address answered 200-399 (after redirects)
  gone     404 or 410, or the site name does not exist
  refused  401, 403, 429, or a robot check (Cloudflare and the like). NOT a dead link: never change a page for it.
  no answer  timeouts, connection errors, 5xx and anything else. Try again later.

Left out on purpose: our own sites (unamente.org, library.unamente.org), the archived copies themselves
(web.archive.org; the table says whether each address has one beside it in the same entry),
and every address of Reasons to be Cheerful (never opened by machine, Verus 1 January 2027).
Standard library only.
"""
import argparse, csv, glob, os, re, socket, ssl, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone

SKIP_HOSTS = ("unamente.org", "reasonstobecheerful.world", "reasonstobecheerful.org")
ARCHIVE = "web.archive.org"
UA = ("UnaMente-library-link-check/1.0 (+https://library.unamente.org/; "
      "one request per address, a few seconds apart)")
DELAY = 4.0      # seconds between any two requests
TIMEOUT = 25
URL_RE = re.compile(r"https?://[^\s)<>\]\"'`»«]+")


def host_of(u):
    return re.sub(r"^https?://([^/:?#]+).*", r"\1", u).lower()


def skipped(u):
    h = host_of(u)
    return any(h == s or h.endswith("." + s) for s in SKIP_HOSTS)


def front(text, key):
    m = re.search(r"^%s:\s*(.*)$" % key, text, re.M)
    return m.group(1) if m else ""


def collect(root):
    """address -> {entries, priority, archived}"""
    found = {}
    for f in sorted(glob.glob(os.path.join(root, "content/entries/*/index.en.md"))):
        entry = f.split(os.sep)[-2]
        t = open(f, encoding="utf-8").read()
        health = "Health" in front(t, "category")
        safety = front(t, "safety_figures").startswith("true")
        prio = 0 if health else (1 if safety else 2)
        urls = [u.rstrip(".,;:") for u in URL_RE.findall(t)]
        archived_targets = set()
        for u in urls:
            if host_of(u) == ARCHIVE:
                m = re.search(r"/web/[^/]+/(https?://.+)$", u)
                if m:
                    archived_targets.add(re.sub(r"^https?://(www\.)?", "", m.group(1)).rstrip("/"))
        for u in urls:
            if host_of(u) == ARCHIVE or skipped(u):
                continue
            d = found.setdefault(u, {"entries": set(), "prio": 2, "archived": set()})
            d["entries"].add(entry)
            d["prio"] = min(d["prio"], prio)
            bare = re.sub(r"^https?://(www\.)?", "", u).rstrip("/")
            d["archived"].add("yes" if bare in archived_targets else "no")
    return found


def probe(url):
    """One try. Returns (box, code, final_url, note)."""
    ctx = ssl.create_default_context()
    req = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "text/html,application/pdf,*/*;q=0.8", "Range": "bytes=0-65535"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=ctx) as r:
            code = r.status
            final = r.geturl()
            head = r.read(65536).decode("utf-8", "replace").lower()
            if "cf-mitigated" in {k.lower() for k in r.headers.keys()} or \
               ("just a moment" in head and "challenge" in head):
                return "refused", code, final, "robot check"
            return "opens", code, final, ""
    except urllib.error.HTTPError as e:
        code = e.code
        final = e.geturl() if hasattr(e, "geturl") else url
        robot = "cf-mitigated" in {k.lower() for k in (e.headers or {}).keys()}
        if code in (404, 410):
            return "gone", code, final, ""
        if code in (401, 403, 429) or robot:
            return "refused", code, final, "robot check" if robot else ""
        if code == 416:   # the server dislikes the Range header but the page is there
            return "opens", code, final, "416 to a part request"
        return "no answer", code, final, ""
    except urllib.error.URLError as e:
        reason = e.reason
        if isinstance(reason, socket.gaierror):
            return "gone", "", url, "no such site (%s)" % reason
        return "no answer", "", url, str(reason)[:120]
    except (socket.timeout, TimeoutError):
        return "no answer", "", url, "timeout"
    except Exception as e:  # keep going whatever one site does
        return "no answer", "", url, (type(e).__name__ + ": " + str(e))[:120]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True, help="path without extension")
    ap.add_argument("--recheck", help="an earlier .csv; try again only what did not open")
    ap.add_argument("--root", default=".")
    ap.add_argument("--limit", type=int, default=0, help="for testing: only the first N addresses")
    a = ap.parse_args()

    found = collect(a.root)
    todo = sorted(found, key=lambda u: (found[u]["prio"], u))
    if a.recheck:
        prev = {r["address"]: r for r in csv.DictReader(open(a.recheck, encoding="utf-8"))}
        todo = [u for u in todo if u in prev and prev[u]["box"] != "opens"]
    if a.limit:
        todo = todo[:a.limit]

    started = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    rows = []
    for i, u in enumerate(todo):
        if i:
            time.sleep(DELAY)
        box, code, final, note = probe(u)
        d = found[u]
        rows.append({
            "box": box, "code": code, "address": u,
            "lands_on": final if final and final.rstrip("/") != u.rstrip("/") else "",
            "entries": " ".join(sorted(d["entries"])),
            "health_or_safety": ["health", "safety", ""][d["prio"]],
            "archived_copy_beside_it": "yes" if d["archived"] == {"yes"} else ("some" if "yes" in d["archived"] else "no"),
            "note": note,
        })
        print("%4d/%d %-9s %s %s" % (i + 1, len(todo), box, code, u), flush=True)

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    fields = ["box", "code", "address", "lands_on", "entries", "health_or_safety", "archived_copy_beside_it", "note"]
    with open(a.out + ".csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)

    count = {b: sum(1 for r in rows if r["box"] == b) for b in ("opens", "gone", "refused", "no answer")}
    with open(a.out + ".md", "w", encoding="utf-8") as fh:
        fh.write("# Source link check%s\n\n" % (" (second try)" if a.recheck else ""))
        fh.write("Started %s. Repository commit %s. %d addresses tried once each, %s s apart.\n\n" % (
            started, os.environ.get("GITHUB_SHA", "(local)")[:7], len(rows), int(DELAY)))
        fh.write("Opens %d · Gone %d · Refused to machines %d · No answer %d\n\n" % (
            count["opens"], count["gone"], count["refused"], count["no answer"]))
        fh.write("A refusal is not a dead link: never change a page for it. No page was changed by this check.\n\n")
        for box in ("gone", "no answer", "refused"):
            sel = [r for r in rows if r["box"] == box]
            if not sel:
                continue
            fh.write("## %s (%d), health and safety pages first\n\n" % (box.capitalize(), len(sel)))
            fh.write("| Code | Address | Lands on | Entries | Page | Archived copy | Note |\n|---|---|---|---|---|---|---|\n")
            for r in sorted(sel, key=lambda r: (["health", "safety", ""].index(r["health_or_safety"]), r["address"])):
                fh.write("| %s | %s | %s | %s | %s | %s | %s |\n" % (
                    r["code"], r["address"], r["lands_on"], r["entries"], r["health_or_safety"],
                    r["archived_copy_beside_it"], r["note"].replace("|", "/")))
            fh.write("\n")
    print(count)


if __name__ == "__main__":
    sys.exit(main())
