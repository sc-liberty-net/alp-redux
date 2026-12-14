"""Look up photos on Wikimedia Commons: searches, category listings, and each file's licence, author and full-size URL.

Sends one request at a time, five seconds apart, and waits when Commons says it is busy.
Run:  python -I tools/commons.py <search|cat|info> <out.txt> <term or title> [more ...]
  search  file search, e.g. "Libertarian National Convention 2022"
  cat     members of a category, e.g. "Category:Reno-Sparks Convention Center"
  info    licence, author and URLs for a file, e.g. "File:Example.jpg"
Results go to <out.txt> (UTF-8); check every licence there before a photo goes on the site.
"""
import json
import sys
import time
import urllib.parse
import urllib.request

UA = {"User-Agent": "alp-redux-photo-lookup/1.0 (static site build)"}
API = "https://commons.wikimedia.org/w/api.php?"


def get(params):
    params["format"] = "json"
    for _ in range(4):
        req = urllib.request.Request(API + urllib.parse.urlencode(params), headers=UA)
        d = json.load(urllib.request.urlopen(req, timeout=30))
        if "error" in d and "busy" in d["error"].get("code", ""):
            time.sleep(10)
            continue
        return d
    return d


def main():
    if len(sys.argv) < 4 or sys.argv[1] not in ("search", "cat", "info"):
        sys.exit(__doc__)
    mode, out_path = sys.argv[1], sys.argv[2]
    out = []
    for arg in sys.argv[3:]:
        if mode == "search":
            d = get({"action": "query", "list": "search", "srnamespace": 6, "srlimit": 40, "srsearch": arg})
            out.append("## " + arg)
            out += [r["title"] for r in d.get("query", {}).get("search", [])] or [json.dumps(d)[:300]]
        elif mode == "cat":
            d = get({"action": "query", "list": "categorymembers", "cmtitle": arg, "cmlimit": 200, "cmtype": "file|subcat"})
            out.append("## " + arg)
            out += [m["title"] for m in d.get("query", {}).get("categorymembers", [])]
        else:
            d = get({"action": "query", "prop": "categories|imageinfo", "iiprop": "url|size|extmetadata",
                     "iiurlwidth": 2400, "titles": arg})
            for p in d["query"]["pages"].values():
                out.append("## " + p["title"])
                out.append("cats: " + "; ".join(c["title"] for c in p.get("categories", [])))
                if "imageinfo" in p:
                    ii = p["imageinfo"][0]
                    m = ii["extmetadata"]
                    out.append(f"{ii['url']} {ii['width']}x{ii['height']}")
                    out.append(f"thumb: {ii.get('thumburl', '')}")
                    for k in ("LicenseShortName", "Artist", "ImageDescription"):
                        out.append(f"{k}: {m.get(k, {}).get('value', '')[:200]}")
        time.sleep(5)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out))


if __name__ == "__main__":
    main()
