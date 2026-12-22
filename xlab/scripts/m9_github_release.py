#!/usr/bin/env python3
"""Create or update a GitHub Release of the fork and attach the update file as M9-1_216.UPD.

    python3 scripts/m9_github_release.py draft   TAG TITLE NOTES.md FILE.upd   # make a draft (not public) and attach
    python3 scripts/m9_github_release.py notes   TAG NOTES.md                  # replace the text of the Release of TAG
    python3 scripts/m9_github_release.py publish TAG                           # make the draft public
    python3 scripts/m9_github_release.py show    TAG
The login is the one git already uses for github.com (`git credential fill`); it is sent only to
api.github.com / uploads.github.com and never printed. The attached file is downloaded again and its
SHA-256 compared. The update file passes the gate before anything is sent.
"""
import hashlib
import json
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

LAB = Path(__file__).resolve().parent.parent


def _repo():
    """owner/name of the fork, from the checkout's own origin (the lab's clone, or this checkout)."""
    for d in (LAB / "repo" / "leica-m9", LAB):
        r = subprocess.run(["git", "-C", str(d), "remote", "get-url", "origin"], capture_output=True, text=True)
        if r.returncode == 0 and "github.com" in r.stdout:
            return r.stdout.strip().split("github.com", 1)[1].lstrip(":/").removesuffix(".git")
    raise SystemExit("no checkout of the fork found")


REPO = _repo()
API = f"https://api.github.com/repos/{REPO}"
ASSET = "M9-1_216.UPD"


def token():
    out = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                         capture_output=True, text=True, check=True).stdout
    for line in out.splitlines():
        if line.startswith("password="):
            return line[9:]
    raise SystemExit("no saved GitHub login")


def call(method, url, tok, data=None, ctype="application/json", accept="application/vnd.github+json"):
    body = data if isinstance(data, (bytes, type(None))) else json.dumps(data).encode()
    req = urllib.request.Request(url, data=body, method=method)
    req.add_header("Authorization", "Bearer " + tok)
    req.add_header("Accept", accept)
    req.add_header("X-GitHub-Api-Version", "2022-11-28")
    req.add_header("User-Agent", "m9-release-script")
    if body is not None:
        req.add_header("Content-Type", ctype)
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {url.split('?')[0]}: HTTP {e.code} {e.read()[:300].decode('utf-8', 'replace')}")
    return raw if accept == "application/octet-stream" else (json.loads(raw) if raw else None)


def find(tok, tag):
    """The Release of a tag, drafts included (a draft is not found by /releases/tags/TAG)."""
    for r in call("GET", f"{API}/releases?per_page=100", tok):
        if r["tag_name"] == tag:
            return r
    return None


def show(r):
    print(f"release {r['name']!r} tag {r['tag_name']} draft={r['draft']} prerelease={r['prerelease']} {r['html_url']}")
    for a in r["assets"]:
        print(f"  asset {a['name']} {a['size']} bytes, state {a['state']}")


def main():
    a = sys.argv[1:]
    if not a:
        print(__doc__)
        return 2
    tok = token()
    if a[0] == "draft" and len(a) == 5:
        tag, title, notes, upd = a[1], a[2], Path(a[3]).read_text(encoding="utf-8"), Path(a[4])
        gate = subprocess.run([sys.executable, str(LAB / "scripts" / "m9_gate.py"), "check", str(upd)], capture_output=True, text=True)
        if gate.returncode != 0 or "[PASS]" not in gate.stdout:
            print(gate.stdout[-600:])
            raise SystemExit("the gate did not pass: nothing sent")
        blob = upd.read_bytes()
        sha = hashlib.sha256(blob).hexdigest()
        if sha not in notes:
            raise SystemExit("the notes do not name this file's SHA-256")
        if find(tok, tag):
            raise SystemExit(f"a Release of {tag} exists already")
        r = call("POST", f"{API}/releases", tok, {"tag_name": tag, "name": title, "body": notes, "draft": True, "prerelease": False})
        up = r["upload_url"].split("{")[0] + "?name=" + ASSET
        asset = call("POST", up, tok, blob, ctype="application/octet-stream")
        back = call("GET", asset["url"], tok, accept="application/octet-stream")
        ok = hashlib.sha256(back).hexdigest() == sha
        print(f"uploaded {ASSET}: {asset['size']} bytes; downloaded again, SHA-256 {'matches' if ok else 'DIFFERS'} ({sha})")
        show(find(tok, tag))
        return 0 if ok else 1
    if a[0] == "notes" and len(a) == 3:
        r = find(tok, a[1]) or sys.exit(f"no Release of {a[1]}")
        call("PATCH", f"{API}/releases/{r['id']}", tok, {"body": Path(a[2]).read_text(encoding="utf-8")})
        show(find(tok, a[1]))
        return 0
    if a[0] == "publish" and len(a) == 2:
        r = find(tok, a[1]) or sys.exit(f"no Release of {a[1]}")
        call("PATCH", f"{API}/releases/{r['id']}", tok, {"draft": False, "make_latest": "true"})
        show(find(tok, a[1]))
        return 0
    if a[0] == "show" and len(a) == 2:
        r = find(tok, a[1]) or sys.exit(f"no Release of {a[1]}")
        show(r)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
