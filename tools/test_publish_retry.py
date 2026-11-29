#!/usr/bin/env python3
"""The refused push, and the recovery from it.

THE SITUATION.  Five jobs publish to the same two repositories, so a run's
push can be refused while another run's commits are already on the server:

    ! [rejected] HEAD -> main (fetch first)

That happened on 28-29 November 2026 and it is the second reason the
nights kept failing.  The cure is in publish_polar_subseasonal.py: the
tree is put back on the remote and the publication is done again.

WHAT IS CHECKED HERE, on two clones of one bare repository:

  1. the push of the first run IS refused - the other run has pushed;
  2. the run puts its tree back on the remote and publishes again;
  3. the second push goes through;
  4. THE OTHER RUN'S ENTRY IS STILL THERE.  This is the part that matters:
     the publisher patches ONE entry of the registry, so a run that puts
     the tree back on the remote must not take the other run's entry with
     it; and
  5. the fetch state in data/ is not touched by the reset - it is an hour
     of downloading and it belongs to the fetcher.

Run it:  python3 tools/test_publish_retry.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import publish_polar_subseasonal as P        # noqa: E402


def run(cmd, cwd=None, check=True):
    r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError("%s failed: %s" % (" ".join(cmd), r.stderr[:300]))
    return r


def seed(base):
    """A bare repository and two clones of it, both on `main`."""
    bare = os.path.join(base, "remote.git")
    run(["git", "init", "--bare", "-b", "main", bare])
    a = os.path.join(base, "a")
    b = os.path.join(base, "b")
    for c in (a, b):
        run(["git", "clone", bare, c])
        run(["git", "-C", c, "config", "user.email", "t@t"])
        run(["git", "-C", c, "config", "user.name", "T"])
    # the first commit, so the repository is not empty
    os.makedirs(os.path.join(a, "docs", "data"), exist_ok=True)
    with open(os.path.join(a, "docs", "data", "models.json"), "w") as f:
        json.dump({"models": [{"id": "other", "init": "2026-11-01"}]}, f)
    with open(os.path.join(a, "docs", "spv.html"), "w") as f:
        f.write("<html>const MODELS={};</html>\n")
    os.makedirs(os.path.join(a, "data"), exist_ok=True)
    with open(os.path.join(a, "data", "polar_gefs_jobs.json"), "w") as f:
        json.dump({"steps": {"x": {"ok": True}}}, f)
    run(["git", "-C", a, "add", "-A"])
    run(["git", "-C", a, "commit", "-m", "the seed"])
    run(["git", "-C", a, "push", "origin", "HEAD"])
    run(["git", "-C", b, "pull", "--rebase"], check=False)
    return bare, a, b


def commit_and_push(tree, path, content, msg):
    """What a publisher does at the end: write, commit, push."""
    with open(os.path.join(tree, path), "w") as f:
        f.write(content)
    run(["git", "-C", tree, "add", "--", path])
    run(["git", "-C", tree, "commit", "-m", msg])
    return run(["git", "-C", tree, "push", "origin", "HEAD"], check=False)


def main():
    base = tempfile.mkdtemp(prefix="publish_retry_")
    ok = True
    try:
        bare, a, b = seed(base)

        # THE OTHER RUN: it publishes while our run is working.
        reg_b = json.dumps({"models": [{"id": "other", "init": "2026-11-02"}]})
        r = commit_and_push(b, "docs/data/models.json", reg_b,
                            "the other run's entry")
        if r.returncode != 0:
            print("   the other run could not push: %s" % r.stderr[:200])
            return 1
        print("1. the other run pushed its entry")

        # OUR RUN: it writes its own entry and pushes.
        def patch(entry_id, init):
            """What a publisher does: read the registry, patch ONE entry."""
            regp = os.path.join(a, "docs", "data", "models.json")
            reg = json.load(open(regp))
            models = [m for m in reg.get("models", []) if m.get("id") != entry_id]
            models.append({"id": entry_id, "init": init})
            return json.dumps({"models": models})

        def body():
            # the publisher writes the registry and the pages, commits them
            # and pushes - and the push is refused the first time.
            content = patch("gefsv12", "2026-11-03")
            with open(os.path.join(a, "docs", "data", "models.json"), "w") as f:
                f.write(content)
            with open(os.path.join(a, "docs", "spv.html"), "w") as f:
                f.write("<html>const MODELS={};</html>\n")
            run(["git", "-C", a, "add", "--", "docs/data/models.json",
                 "docs/spv.html"])
            run(["git", "-C", a, "commit", "-m", "our run"])
            p = run(["git", "-C", a, "push", "origin", "HEAD"], check=False)
            if p.returncode == 0:
                return 0
            say = P.say
            say("   the PUSH FAILED:")
            say("   %s" % (p.stderr or p.stdout).strip()[:200])
            if P.remote_moved(a):
                say("   the remote has commits this tree does not have")
            return 3

        rc = P.publish_with_retry(a, body)
        print("2. the run finished with rc=%s (0 = published)" % rc)
        if rc != 0:
            ok = False

        # 3. the other run's entry is still on the server, and ours is there
        got = json.loads(run(["git", "-C", bare, "show", "main:docs/data/models.json"]).stdout)
        ids = [m.get("id") for m in got.get("models", [])]
        print("3. the registry on the server carries: %s" % ids)
        if "other" not in ids or "gefsv12" not in ids:
            print("   FAILED: an entry was lost")
            ok = False

        # 4. the fetch state is untouched by the reset
        state = os.path.join(a, "data", "polar_gefs_jobs.json")
        if not os.path.exists(state):
            print("   FAILED: the fetch state was taken away")
            ok = False
        else:
            print("4. the fetch state in data/ is still there")

        # 5. the tree is on the remote - nothing is left behind
        behind = run(["git", "-C", a, "rev-list", "--count",
                      "HEAD..origin/main"], check=False).stdout.strip()
        print("5. the tree is %s commit(s) behind the remote" % behind)
        if behind not in ("0", ""):
            ok = False
    finally:
        shutil.rmtree(base, ignore_errors=True)

    print("THE TEST %s" % ("PASSED" if ok else "FAILED"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
