from concurrent.futures import ThreadPoolExecutor, as_completed
import re
import time
from pathlib import Path
from urllib.parse import quote
import requests
from bs4 import BeautifulSoup

API_URL = "https://blox-fruits.fandom.com/api.php"
WIKI_BASE = "https://blox-fruits.fandom.com/wiki/"
HEADERS = {
    "User-Agent": "BloxFruitsSingleFileMirror/1.0 (github-actions-bot)"
}
OUT_FILE = Path("docs/wiki.txt")
MAX_WORKERS = 6


def get_all_titles() -> list[str]:
    titles = []
    params = {
        "action": "query",
        "list": "allpages",
        "apnamespace": 0,
        "aplimit": 500,
        "format": "json",
    }
    with requests.Session() as session:
        while True:
            resp = session.get(API_URL, params=params, headers=HEADERS, timeout=15)
            resp.raise_for_status()
            data = resp.json()
            for page in data.get("query", {}).get("allpages", []):
                titles.append(page["title"])
            if "continue" in data:
                params["apcontinue"] = data["continue"]["apcontinue"]
            else:
                break
    return titles


def clean_html_to_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    for selector in [
        "script",
        "style",
        ".mw-editsection",
        ".navbox",
        ".portable-infobox",
        ".toc",
        ".reference",
        ".mw-references-wrap",
    ]:
        for el in soup.select(selector):
            el.decompose()

    text = soup.get_text(separator="\n")
    lines = [line.strip() for line in text.splitlines()]
    non_empty = [line for line in lines if line]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(non_empty))


def fetch_one(title: str) -> str | None:
    params = {
        "action": "parse",
        "page": title,
        "prop": "text",
        "format": "json",
    }
    resp = requests.get(API_URL, params=params, headers=HEADERS, timeout=15)
    resp.raise_for_status()
    data = resp.json()
    parse_obj = data.get("parse")
    if not parse_obj:
        return None
    pageid = parse_obj.get("pageid")
    html = parse_obj.get("text", {}).get("*", "")
    text = clean_html_to_text(html)
    if not text:
        return None
    url = WIKI_BASE + quote(title.replace(" ", "_"))
    return (
        "========================================\n"
        f"TITLE: {title}\n"
        f"PAGEID: {pageid}\n"
        f"URL: {url}\n"
        "========================================\n"
        f"{text}\n\n"
    )


def main() -> None:
    OUT_FILE.parent.mkdir(parents=True, exist_ok=True)
    generated_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    titles = get_all_titles()
    print(f"Found {len(titles)} articles. Fetching with {MAX_WORKERS} workers...", flush=True)

    blocks: list[str] = []
    done = 0

    with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {executor.submit(fetch_one, title): title for title in titles}
        for future in as_completed(futures):
            title = futures[future]
            done += 1
            try:
                block = future.result()
                if block:
                    blocks.append(block)
            except Exception as exc:
                print(f"Skipping '{title}': {exc}", flush=True)

            if done % 100 == 0 or done == len(titles):
                print(f"Processed {done}/{len(titles)}...", flush=True)

    header = (
        "# BLOX FRUITS WIKI PLAIN TEXT MIRROR\n"
        f"# GENERATED_AT: {generated_at}\n"
        f"# SOURCE: {WIKI_BASE}\n"
        f"# ARTICLE_COUNT: {len(blocks)}\n\n"
    )

    OUT_FILE.write_text(header + "".join(blocks), encoding="utf-8")
    print(f"Wrote {len(blocks)} articles to {OUT_FILE}", flush=True)


if __name__ == "__main__":
    main()
