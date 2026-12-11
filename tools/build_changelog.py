"""The site's update log: every published version and what changed.

THE OWNER'S ASK (30 November 2026): *"a site update log on the dev page
displaying each version and what changed."*

WHAT THIS IS.  The log is read from the repository's own history, so it
cannot go stale: every commit that changed the published site is a
release, and it is listed with the change it carried.  The version of a
release is the commit's own timestamp, written the way the site writes
its version stamps (YYYYMMDDHHMMSS), and the figures' own build stamp -
the registry's version - is carried beside it, because the data and the
site are not always built at the same minute.

THE ENTRIES.  A commit that touched `docs/` is a release: the pages that
are served are exactly the files in that directory.  A commit that only
touched the code is not a release of its own, but it is a change that
the NEXT release carries, so it is attached to the release that follows
it - which is what a reader wants to know: "what changed in this
version?" and not "which commit touched which file?".

The page is written by `build_site.py`, which owns the house style; this
script only writes the data.

Run:  python3 tools/build_changelog.py
"""
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "docs", "data", "changelog.json")

# how much of a commit's body the page shows.  The bodies are the house's
# own notes: they say what was wrong and what was done about it, and the
# first paragraph is the part that answers "what changed".
DETAIL_CHARS = 700


def git(*args):
    r = subprocess.run(["git"] + list(args), cwd=ROOT, capture_output=True,
                       text=True, timeout=120)
    if r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr[:300]))
    return r.stdout


def commits():
    """-> [(sha, date, subject, body)], newest first."""
    raw = git("log", "--date=short", "--format=%H\x1f%ad\x1f%s\x1f%b\x1e")
    out = []
    for rec in raw.split("\x1e"):
        rec = rec.strip("\n")
        if not rec.strip():
            continue
        parts = rec.split("\x1f")
        if len(parts) < 3:
            continue
        sha = parts[0].strip()
        date = parts[1].strip()
        subject = parts[2].strip()
        body = parts[3].strip() if len(parts) > 3 else ""
        out.append((sha, date, subject, body))
    return out


def releases():
    """-> the set of commits that changed the published site."""
    raw = git("log", "--format=%H", "--name-only", "--", "docs/")
    out = set()
    for line in raw.splitlines():
        line = line.strip()
        if len(line) == 40 and all(c in "0123456789abcdef" for c in line.lower()):
            out.add(line)
    return out


def build_version():
    """-> the registry's own version stamp: the figures' build."""
    p = os.path.join(ROOT, "docs", "data", "models.json")
    if not os.path.exists(p):
        return ""
    try:
        return str(json.load(open(p)).get("version") or "")
    except Exception:
        return ""


def first_paragraph(body):
    """The body's first paragraph, cut to a readable length."""
    if not body:
        return ""
    para = body.split("\n\n")[0].strip()
    para = " ".join(para.split())
    if len(para) > DETAIL_CHARS:
        para = para[:DETAIL_CHARS].rsplit(" ", 1)[0] + "\u2026"
    return para


def main():
    if not os.path.isdir(os.path.join(ROOT, ".git")):
        print("   no git history here, so there is no log to write")
        return 0
    rel = releases()
    cs = commits()
    entries = []
    pending = []
    # THE COMMITS SINCE THE NEWEST RELEASE: what the build that is
    # running now is about to publish.  The loop walks the history newest
    # first, so the first group it collects is that one.
    head_pending = []
    for sha, date, subject, body in cs:
        if sha in rel:
            if not entries:
                head_pending = list(pending)
            changes = []
            for psha, pdate, psubject, pbody in reversed(pending):
                changes.append({"sha": psha, "date": pdate,
                                "subject": psubject,
                                "detail": first_paragraph(pbody)})
            pending = []
            # the release commit itself carries the site build; its own
            # subject is often just "Update the development site", so it is
            # only listed when it brought nothing else
            if subject.lower().startswith("update the") and not changes:
                changes.append({"sha": sha, "date": date,
                                "subject": subject, "detail": ""})
            stamp = git("show", "-s", "--format=%cI", sha).strip()
            version = ""
            if stamp:
                # the digits of the commit's own timestamp, the way the site
                # writes its version stamps: 20261130171020
                digits = "".join(c for c in stamp if c.isdigit())
                version = digits[:14]
            entries.append({
                "version": version,
                "date": date,
                "sha": sha[:7],
                "subject": subject,
                "detail": first_paragraph(body),
                "changes": changes,
            })
        else:
            pending.append((sha, date, subject, body))

    # THE RELEASE THAT IS BEING BUILT.
    #
    # The log is written from the history, and the release commit does
    # not exist yet when the site is built - so the version that is being
    # published was NOT in the log, and the log's newest entry was the
    # release BEFORE it.  The site was updated and the log said nothing
    # had happened, which is the one thing the log is for.
    #
    # So the build in progress gets its own entry, carrying the changes
    # it is about to publish.  When the release commit exists, the next
    # build moves those changes under it and this entry goes away - so
    # nothing is listed twice.
    if head_pending:
        import datetime
        today = datetime.date.today().isoformat()
        subject = os.environ.get("RELEASE_MSG") or "the site, rebuilt"
        changes = []
        for psha, pdate, psubject, pbody in reversed(head_pending):
            changes.append({"sha": psha, "date": pdate,
                            "subject": psubject,
                            "detail": first_paragraph(pbody)})
        entries.insert(0, {
            "version": build_version(),
            "date": today,
            "sha": "",
            "subject": subject,
            "detail": "",
            "changes": changes,
            "current": True,
        })

    doc = {
        "current": {"version": build_version(),
                    "sha": (cs[0][0][:7] if cs else ""),
                    "date": (cs[0][1] if cs else "")},
        "entries": entries,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(doc, f, indent=1)
    print("   %d release(s), %d change(s) written to %s"
          % (len(entries),
             sum(len(e["changes"]) for e in entries),
             os.path.relpath(OUT, ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
