#!/usr/bin/env python3
"""
The general publisher must not stay silent after a refused push.

A refused push is permanent, not a hiccup: the tree stays behind the
server, so every later push from it is refused the same way.  The site
then stops updating and every run reports the same failure - which is
what the general publisher (push_to_github.sh, the one the December
seasonal release goes through) used to do.

tools/push_retry.sh repairs it: a RESET onto the remote, the registry and
the pages taken from the remote (so a narrow publisher's patched entry
survives), the pages rebuilt from that registry, and the push done again.

This test proves it on two clones of one bare repository:

  1. the refused push is detected;
  2. the retry goes through;
  3. the other run's registry entry is still in the registry;
  4. this run's new asset is published;
  5. the pages are rebuilt from the remote's registry.

Run it directly:

    python3 tools/test_push_retry.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

# a stand-in for build_site.py: the pages are rebuilt from the registry,
# exactly as the real build does (it reads docs/data/models.json and
# writes the pages that carry it).
STUB_BUILD = '''#!/usr/bin/env python3
import json, os
root = os.path.dirname(os.path.abspath(__file__))
reg = json.load(open(os.path.join(root, "docs", "data", "models.json")))
with open(os.path.join(root, "docs", "index.html"), "w") as fh:
    fh.write("<html>registry: " + json.dumps(reg) + "</html>")
print("stub build: the pages are rebuilt from the registry")
'''


def run(cmd, cwd):
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr)


def clone(url, path):
    run(f"git clone -q {url} {path}", os.path.dirname(path))
    run("git config user.name test", path)
    run("git config user.email test@test", path)


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)


def main():
    tmp = tempfile.mkdtemp(prefix="push-retry-")
    try:
        url = os.path.join(tmp, "remote.git")
        a = os.path.join(tmp, "a")
        b = os.path.join(tmp, "b")

        run(f"git init --bare -q {url}", tmp)
        run("git symbolic-ref HEAD refs/heads/main", url)
        for p in (a, b):
            clone(url, p)
            run("git symbolic-ref HEAD refs/heads/main", p)

        # the seed: a registry with one entry, a page and an asset
        for p in (a, b):
            write(os.path.join(p, "docs", "data", "models.json"),
                  json.dumps({"models": [{"id": "seed"}]}))
            write(os.path.join(p, "docs", "index.html"), "<html>seed</html>")
            write(os.path.join(p, "docs", "assets", "old.png"), "old")
            run("git add -A", p)
            run('git commit -q -m "seed"', p)
        rc, _ = run("git push -q origin main", a)
        assert rc == 0, "the seed push failed"
        run("git fetch -q origin", b)
        run("git reset -q --hard origin/main", b)

        # run A publishes its registry entry and pushes
        write(os.path.join(a, "docs", "data", "models.json"),
              json.dumps({"models": [{"id": "seed"}, {"id": "run-a"}]}))
        write(os.path.join(a, "docs", "index.html"), "<html>run a</html>")
        run("git add -A", a)
        run('git commit -q -m "charts: run A"', a)
        rc, _ = run("git push -q origin main", a)
        assert rc == 0, "run A's push failed"
        print("ok  run A published and pushed")

        # run B builds its own site - a new asset and its own page - and is
        # refused, because A moved the remote
        write(os.path.join(b, "docs", "assets", "new.png"), "new")
        write(os.path.join(b, "docs", "index.html"), "<html>run b</html>")
        run("git add -A", b)
        run('git commit -q -m "charts: run B"', b)
        rc, out = run("git push origin main", b)
        assert rc != 0, "run B's push should have been refused"
        assert "rejected" in out, f"unexpected refusal: {out}"
        print("ok  the second push is refused, as expected")

        # the repair: the retry script, run exactly as push_to_github.sh
        # runs it
        os.makedirs(os.path.join(b, "tools"), exist_ok=True)
        shutil.copyfile(os.path.join(ROOT, "tools", "push_retry.sh"),
                        os.path.join(b, "tools", "push_retry.sh"))
        os.chmod(os.path.join(b, "tools", "push_retry.sh"), 0o755)
        write(os.path.join(b, "build_site.py"), STUB_BUILD)
        run("git add -A", b)
        run('git commit -q -m "the retry script"', b)

        rc, out = run("./tools/push_retry.sh main", b)
        assert rc == 0, f"the retry did not go through:\n{out}"
        print("ok  the retry goes through")

        # the remote carries run A's registry entry
        show = run("git show origin/main:docs/data/models.json", b)[1]
        reg = json.loads(show)
        ids = [m.get("id") for m in reg.get("models", [])]
        assert "run-a" in ids, f"the other run's entry was lost: {ids}"
        print("ok  the other run's registry entry is still there")

        # and this run's new asset is published
        rc, _ = run("git cat-file -e origin/main:docs/assets/new.png", b)
        assert rc == 0, "the new asset was not published"
        print("ok  this run's new asset is published")

        # the page was rebuilt from the remote's registry
        rc, page = run("git show origin/main:docs/index.html", b)
        assert rc == 0, "the page is missing"
        assert "run-a" in page, f"the page was not rebuilt from the registry:\n{page}"
        print("ok  the pages are rebuilt from the remote's registry")

        print("\nok  the general publisher recovers from a refused push")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
