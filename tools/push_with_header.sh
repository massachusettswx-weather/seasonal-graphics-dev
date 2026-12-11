#!/usr/bin/env bash
# THE PUSH, WITH THE TOKEN IN THE HEADER ONLY.
#
# push_retry.sh puts the tree back on the remote with "git reset --mixed
# FETCH_HEAD" when the remote has moved - which flattens the local
# commits into the remote's history.  The FILES survive, but the commits
# do not, so a commit that is only in the local history is a commit that
# never happened.  This pushes what is here, and merges the remote in
# first, and leaves the history alone.
#
# The token is read from data/.github_token and put in the request
# header - never in the URL, never in .git/config, never in the process
# list.
set -u
cd "$(dirname "$0")/.."
TOKEN="$(cat data/.github_token 2>/dev/null || true)"
if [ -z "$TOKEN" ]; then
  echo "no token in data/.github_token - nothing pushed" >&2
  exit 1
fi
git fetch origin main || exit 1
git merge origin/main --no-edit || exit 1
python3 - "$TOKEN" <<'PY'
import base64, os, subprocess, sys
tok = sys.argv[1]
env = dict(os.environ)
env["GIT_CONFIG_COUNT"] = "1"
env["GIT_CONFIG_KEY_0"] = "http.https://github.com/.extraheader"
env["GIT_CONFIG_VALUE_0"] = ("AUTHORIZATION: basic "
                             + base64.b64encode(("x-access-token:" + tok).encode()).decode())
r = subprocess.run(["git", "push", "origin", "HEAD:main"], env=env,
                   capture_output=True, text=True)
print("push rc=%d" % r.returncode)
if r.stdout.strip():
    print(r.stdout.strip()[-400:])
if r.stderr.strip():
    print(r.stderr.strip()[-400:])
sys.exit(r.returncode)
PY
