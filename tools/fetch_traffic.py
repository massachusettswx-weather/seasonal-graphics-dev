"""How many people have looked at the site.

THE OWNER'S ASK (30 November 2026): *"a dashboard to see how many users
viewed the site."*

WHERE THE NUMBERS COME FROM.  GitHub counts the traffic to a Pages
site itself, and it is the only count that exists for this site: there
is no analytics script on the pages, and there will not be one - the
site is a set of static files served by GitHub Pages, and a reader's
visit is not the site's business.  The API is the one the publisher
already has a token for:

    GET /repos/{owner}/{repo}/traffic/views
    GET /repos/{owner}/{repo}/traffic/clones

Both answer with the TOTAL over the last fourteen days and the daily
counts for those fourteen days.  Fourteen days is all GitHub keeps, so
the dashboard says so: it is a fortnight, not a total.

THE TOKEN.  The repository's own token, read from `data/.github_token`
(mode 600, never in the repository).  It is not printed, not written to
the page and not committed.

WHAT IS WRITTEN.  `docs/data/traffic.json`, which the dashboard page
reads.  The page is written by `build_site.py`, which owns the house
style.

Run:  python3 tools/fetch_traffic.py
"""
import datetime
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "docs", "data", "traffic.json")

OWNER = "massachusettswx-weather"
# the operational site first, then the development copy
REPOS = ["seasonal-graphics", "seasonal-graphics-dev"]
API = "https://api.github.com"


def token():
    p = os.path.join(DATA, ".github_token")
    if not os.path.exists(p):
        return ""
    with open(p) as f:
        return f.read().strip()


def traffic(s, repo, kind):
    """-> (count, uniques, [(date, count, uniques)]) for one repo."""
    r = s.get("%s/repos/%s/%s/traffic/%s" % (API, OWNER, repo, kind),
              headers={"Accept": "application/vnd.github+json"},
              timeout=60)
    if r.status_code != 200:
        print("   %s %s: HTTP %d (%s)"
              % (repo, kind, r.status_code, r.text[:120].replace("\n", " ")))
        return None
    d = r.json()
    days = []
    for row in d.get(kind, []):
        ts = row.get("timestamp")
        day = ""
        if ts:
            # GitHub sends the day as an ISO string ("2026-11-17T00:00:00Z");
            # an older shape sent the seconds since the epoch
            if isinstance(ts, str):
                day = ts[:10]
            else:
                day = datetime.datetime.utcfromtimestamp(
                    int(ts)).strftime("%Y-%m-%d")
        days.append({"date": day, "count": int(row.get("count") or 0),
                     "uniques": int(row.get("uniques") or 0)})
    days.sort(key=lambda x: x["date"])
    return {"total": int(d.get("count") or 0),
            "uniques": int(d.get("uniques") or 0),
            "days": days}


def main():
    import requests
    tok = token()
    if not tok:
        print("   there is no token in data/.github_token, so there is no"
              " count to fetch")
        return 1
    s = requests.Session()
    s.headers.update({"Authorization": "Bearer %s" % tok,
                      "Accept": "application/vnd.github+json",
                      "X-GitHub-Api-Version": "2022-11-28"})
    out = {"fetched": datetime.datetime.utcnow().strftime("%Y-%m-%d %H:%M UTC"),
           "window_days": 14,
           "repos": []}
    for repo in REPOS:
        v = traffic(s, repo, "views")
        if v is None:
            continue
        c = traffic(s, repo, "clones") or {"total": 0, "uniques": 0, "days": []}
        out["repos"].append({
            "repo": repo,
            "url": "https://github.com/%s/%s" % (OWNER, repo),
            "views": v["total"],
            "uniques": v["uniques"],
            "clones": c["total"],
            "clone_uniques": c["uniques"],
            "days": v["days"],
        })
        print("   %-24s %d view(s), %d unique, %d day(s)"
              % (repo, v["total"], v["uniques"], len(v["days"])))
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, indent=1)
    print("   wrote %s" % os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
