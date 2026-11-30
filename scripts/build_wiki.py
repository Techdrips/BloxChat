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


def get_all_titles(session: requests.Session) -> list[str]:
    titles = []
    params = {
        "action": "query",
        "list": "allpages",
        "apnamespace": 0,  # main articles only
        "aplimit": 500,
        "format": "json",
    }
    while True:
        resp = session.get(API_URL, params=params, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        data = resp.json()
        for page in data.get("query", {}).get("allpages", []):
            titles.append(page["title"])
        if "continue" in data:
            params["apcontinue"] = data["continue"]["apcontinue"]
        else:
            break
        time.sleep(0.2)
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


def fetch_article_text(session: requests.Session, title: str) -> tuple[int | None, str]:
    params = {
        "action": "parse",
        "page": title,
        "prop": "text",
        "format": "json",
    }
    resp = session.get(API_URL, params=params, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    data = resp.json()
    parse_obj = data.get("parse")
    if not parse_obj:
        return None, ""
    pageid = parse_obj.get("pageid")
    html = parse_obj.get("text", {}).get("*", "")
    return pageid, clean_html_to_text(html)


def format_article_block(title: str, pageid: int | None, url: str, text: str) -> str:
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
    blocks = []

    with requests.Session() as session:
        titles = get_all_titles(session)
        print(f"Found {len(titles)} articles. Fetching...")

        for i, title in enumerate(titles, start=1):
            try:
                pageid, text = fetch_article_text(session, title)
                if text:
                    url = WIKI_BASE + quote(title.replace(" ", "_"))
                    blocks.append(format_article_block(title, pageid, url, text))
            except Exception as exc:
                print(f"Skipping '{title}' due to error: {exc}")

            if i % 100 == 0:
                print(f"Processed {i}/{len(titles)}...")
            time.sleep(0.15)

    header = (
        "# BLOX FRUITS WIKI PLAIN TEXT MIRROR\n"
        f"# GENERATED_AT: {generated_at}\n"
        f"# SOURCE: {WIKI_BASE}\n"
        f"# ARTICLE_COUNT: {len(blocks)}\n\n"
    )

    OUT_FILE.write_text(header + "".join(blocks), encoding="utf-8")
    print(f"Wrote {len(blocks)} articles to {OUT_FILE}")


if __name__ == "__main__":
    main()