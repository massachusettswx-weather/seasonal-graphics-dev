#!/usr/bin/env python3
"""
A publish must never roll the pipeline's own source back.

ON 9 DECEMBER 2026 IT DID.  A watcher that had been running since the
previous evening published a build from its own older copy of the
pipeline: the commit rolled back the rename of the SFS, deleted a tool
that had been added, and every panel went back to the older name.  The
site said "NOAA SFSv1" for a day.

The cause was the repair.  When a push is refused the publisher puts the
tree back on the remote with a reset --mixed, and that reset moves the
HEAD and leaves the WORKING TREE alone.  The tree's files are then older
than the commit they sit on, and the publish that follows takes the
whole tree with it - so a file the remote has newer is committed as a
REVERT of the remote's own change.

tools/sync_source.py is the fix: a file the tree's own work touched is
kept, and a file whose copy in the tree is an older version is taken
from the remote.

This test proves it on two clones of one bare repository:

  1. the stale tree's repair does NOT roll the remote's newer source
     back - this is the accident, reproduced;
  2. the tree's own work is kept, even when the remote has a different
     copy of the same file;
  3. the site's own output and the fetch state are left alone.

    python3 tools/test_sync_source.py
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
# exactly as the real build does.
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


def read(path):
    with open(path) as fh:
        return fh.read()


def main():
    tmp = tempfile.mkdtemp(prefix="sync-source-")
    try:
        url = os.path.join(tmp, "remote.git")
        a = os.path.join(tmp, "a")
        b = os.path.join(tmp, "b")

        run(f"git init --bare -q {url}", tmp)
        run("git symbolic-ref HEAD refs/heads/main", url)
        for p in (a, b):
            clone(url, p)
            run("git symbolic-ref HEAD refs/heads/main", p)

        # the seed: a source file, a registry, a page, and the tools that
        # do the publishing
        for p in (a, b):
            write(os.path.join(p, "init_info.py"), 'SFS_NAME = "OLD"\n')
            write(os.path.join(p, "docs", "data", "models.json"),
                  json.dumps({"models": [{"id": "seed"}]}))
            write(os.path.join(p, "docs", "index.html"), "<html>seed</html>")
            write(os.path.join(p, "build_site.py"), STUB_BUILD)
            os.makedirs(os.path.join(p, "tools"), exist_ok=True)
            for tool in ("push_retry.sh", "sync_source.py"):
                shutil.copyfile(os.path.join(ROOT, "tools", tool),
                                os.path.join(p, "tools", tool))
            os.chmod(os.path.join(p, "tools", "push_retry.sh"), 0o755)
            run("git add -A", p)
            run('git commit -q -m "seed"', p)
        run("git push -q origin main", a)

        # the other run moves the source forward and publishes it
        write(os.path.join(a, "init_info.py"), 'SFS_NAME = "NEW"\n')
        run("git add -A", a)
        run('git commit -q -m "the rename"', a)
        run("git push -q origin main", a)
        run("git fetch -q origin main", b)
        assert "NEW" in run("git show origin/main:init_info.py", b)[1], \
            "the other run's source is not on the remote"
        print("ok  the other run's newer source is on the remote")

        # THIS tree is stale: it still holds the old copy of the source
        assert "OLD" in read(os.path.join(b, "init_info.py")), \
            "the stale tree should still hold the old copy"
        print("ok  the tree is stale - it holds the old copy of the source")

        # it builds its own site and publishes, and the push is refused
        write(os.path.join(b, "docs", "assets", "new.png"), "new")
        run("git add -A", b)
        run('git commit -q -m "charts: run B"', b)
        rc, out = run("git push origin main", b)
        assert rc != 0, "the push should have been refused"
        print("ok  the push is refused, as expected")

        # the repair
        rc, out = run("./tools/push_retry.sh main", b)
        assert rc == 0, f"the repair did not go through:\n{out}"
        print("ok  the repair goes through")

        # THE SOURCE MUST NOT BE ROLLED BACK
        run("git fetch -q origin main", b)
        show = run("git show origin/main:init_info.py", b)[1]
        assert "NEW" in show, ("the repair committed a REVERT of the "
                               f"remote's source:\n{show}")
        print("ok  the remote's newer source survived the repair")

        # the tree's own work is kept: a change the tree has made and not
        # yet published is not thrown away
        write(os.path.join(b, "init_info.py"), 'SFS_NAME = "MINE"\n')
        run("git add -A", b)
        run('git commit -q -m "my own change"', b)
        rc, out = run("python3 tools/sync_source.py origin/main "
                      "--base HEAD --tree .", b)
        assert rc == 0, f"the source sync failed:\n{out}"
        assert "MINE" in read(os.path.join(b, "init_info.py")), \
            "the tree's own work was thrown away"
        print("ok  the tree's own work is kept")

        # the site's own output and the fetch state are not touched
        write(os.path.join(b, "docs", "index.html"), "<html>this run</html>")
        write(os.path.join(b, "data", "state.json"), '{"fetched": "now"}')
        run("git add -A", b)
        run('git commit -q -m "the site and the state"', b)
        write(os.path.join(b, "docs", "index.html"), "<html>newer</html>")
        write(os.path.join(b, "data", "state.json"), '{"fetched": "newer"}')
        rc, out = run("python3 tools/sync_source.py origin/main "
                      "--base HEAD --tree .", b)
        assert rc == 0, f"the source sync failed:\n{out}"
        assert "newer" in read(os.path.join(b, "docs", "index.html")), \
            "the site's own page was taken from the remote"
        assert "newer" in read(os.path.join(b, "data", "state.json")), \
            "the fetch state was taken from the remote"
        print("ok  the site's own output and the fetch state are left alone")

        print("\nok  a publish cannot roll the pipeline's source back")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
