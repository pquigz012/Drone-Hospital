#!/usr/bin/env python3
"""Tell Bing (and every other IndexNow search engine) which pages changed.

Run by .github/workflows/indexnow.yml after each push that changes a page.
Only pages listed in sitemap.xml are ever sent, so noindex pages (privacy, terms,
login, 404, shop.html) are never submitted.

Usage:
  python3 tools/indexnow.py                 # pages changed between $BEFORE and $AFTER (set by the workflow)
  python3 tools/indexnow.py --all           # every page in the sitemap
  python3 tools/indexnow.py --dry-run ...   # print what would be sent, send nothing
  python3 tools/indexnow.py page.html ...   # these pages only
"""
import json, os, re, subprocess, sys, urllib.request, urllib.error

HOST = "pq-robotics.com"
SITE = "https://pq-robotics.com/"
KEY = "c4bcc7a7df812bf085388478474c3d18"          # the key file c4bcc7a7df812bf085388478474c3d18.txt sits at the site root
ENDPOINT = "https://api.indexnow.org/indexnow"    # shared by Bing, Yandex, Seznam, Naver and others
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sitemap_urls(text=None):
    if text is None:
        with open(os.path.join(ROOT, "sitemap.xml"), encoding="utf-8") as f:
            text = f.read()
    return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)


def url_for(path):
    path = path.strip().lstrip("./")
    if path == "index.html":
        return SITE
    return SITE + path


def git(*args):
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=True).stdout


def changed_urls(before, after, allowed):
    """Pages changed in the push, plus anything newly added to the sitemap."""
    files = git("diff", "--name-only", before, after).split()
    urls = [url_for(f) for f in files if f.endswith(".html") and "/" not in f]
    if "sitemap.xml" in files:
        try:
            old = set(sitemap_urls(git("show", f"{before}:sitemap.xml")))
        except subprocess.CalledProcessError:
            old = set()
        urls += [u for u in allowed if u not in old]
    seen, out = set(), []
    for u in urls:
        if u in allowed and u not in seen:
            seen.add(u); out.append(u)
    return out


def submit(urls):
    body = json.dumps({"host": HOST, "key": KEY, "keyLocation": f"{SITE}{KEY}.txt", "urlList": urls}).encode()
    req = urllib.request.Request(ENDPOINT, data=body, method="POST",
                                 headers={"Content-Type": "application/json; charset=utf-8"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def main(argv):
    dry = "--dry-run" in argv
    argv = [a for a in argv if a != "--dry-run"]
    allowed = sitemap_urls()
    before, after = os.environ.get("BEFORE", ""), os.environ.get("AFTER", "HEAD")

    if "--all" in argv or os.environ.get("EVENT") == "workflow_dispatch":
        urls = allowed
    elif argv:
        urls = [u for u in (url_for(a) for a in argv) if u in allowed]
    elif before and not re.fullmatch(r"0+", before):
        try:
            urls = changed_urls(before, after, allowed)
        except subprocess.CalledProcessError:
            print("Could not compare commits (history too short); sending every sitemap page.")
            urls = allowed
    else:
        urls = allowed

    if not urls:
        print("No sitemap pages changed. Nothing to send.")
        return 0
    print("Pages:\n  " + "\n  ".join(urls))
    if dry:
        print("Dry run: nothing sent.")
        return 0

    status = submit(urls)
    meaning = {200: "OK, received", 202: "Accepted (key check pending, normal the first time)",
               400: "Bad request", 403: "Key not valid (is the key file live?)",
               422: "URLs don't match the host or key", 429: "Too many requests, try later"}
    print(f"IndexNow replied {status}: {meaning.get(status, 'unexpected reply')}")
    return 0 if status in (200, 202) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
