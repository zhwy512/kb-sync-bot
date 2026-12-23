import hashlib
import json
import re
from pathlib import Path
from bs4 import BeautifulSoup
from markdownify import markdownify as md
import requests

ARTICLES_API_URL = (
    "https://support.optisigns.com/api/v2/help_center/en-us/articles.json"
)
YOUTUBE_SEARCH_URL = (
    "https://support.optisigns.com/api/v2/help_center/articles/search.json"
)

OUTPUT_DIR = Path("data/articles")
STATE_PATH = Path("data/state.json")

TARGET_GENERAL_COUNT = 40
TARGET_YOUTUBE_COUNT = 10
PER_PAGE = 25


def slugify(text: str) -> str:
    """Create a safe <slug>.md filename."""
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-") or "untitled"


def compute_hash(text: str) -> str:
    """Compute SHA-256 hash to detect new or updated articles."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def transform_callout_tables(soup: BeautifulSoup) -> None:
    """Convert NOTE/TIP/IMPORTANT/WARNING wysiwyg tables into clean blockquotes."""
    callout_keywords = ("NOTE", "TIP", "IMPORTANT", "WARNING")
    for figure in soup.find_all("figure", class_="wysiwyg-table"):
        text = figure.get_text(" ", strip=True)
        upper_text = text.upper()
        if any(
            upper_text.startswith(kw) or f"{kw}:" in upper_text[:20]
            for kw in callout_keywords
        ):
            blockquote = soup.new_tag("blockquote")
            p = soup.new_tag("p")
            p.string = text
            blockquote.append(p)
            figure.replace_with(blockquote)


def remove_boilerplate(markdown_text: str) -> str:
    """Strip common footer boilerplate from articles."""
    patterns = [
        r"(?is)\n*#{1,4}\s*That[’']s all!.*$",
        r"(?is)\n*OptiSigns is the leader in digital signage software.*$",
    ]
    for pattern in patterns:
        markdown_text = re.sub(pattern, "", markdown_text)
    return markdown_text.strip()


def clean_html_to_markdown(html_content: str) -> str:
    """Clean Zendesk HTML and convert it to RAG-ready Markdown."""
    if not html_content:
        return ""

    soup = BeautifulSoup(html_content, "html.parser")

    # 1. Remove non-content tags
    for tag in soup.find_all(
        ["script", "style", "nav", "footer", "aside", "video", "iframe"]
    ):
        tag.decompose()

    # 2. Convert callout tables into blockquotes
    transform_callout_tables(soup)

    # 3. Convert to Markdown (preserve headings, code blocks, links; strip images)
    cleaned_md = md(
        str(soup),
        heading_style="ATX",
        bullets="-",
        strip=["img"],
    )

    # 4. Strip boilerplate and normalize blank lines
    cleaned_md = remove_boilerplate(cleaned_md)
    cleaned_md = re.sub(r"\n{3,}", "\n\n", cleaned_md).strip()
    return cleaned_md


def fetch_general_articles(limit: int = TARGET_GENERAL_COUNT) -> list[dict]:
    """Fetch default articles via paginated /articles.json endpoint."""
    articles = []
    url = f"{ARTICLES_API_URL}?per_page={PER_PAGE}&page=1"
    headers = {"User-Agent": "KB-Sync-Bot/1.0"}

    while url and len(articles) < limit:
        print(f"[General] Fetching: {url}")
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        batch = data.get("articles", [])
        if not batch:
            break

        for item in batch:
            if item.get("draft"):
                continue
            articles.append(item)
            if len(articles) >= limit:
                break

        url = data.get("next_page")

    return articles


def fetch_youtube_articles(limit: int = TARGET_YOUTUBE_COUNT) -> list[dict]:
    """Fetch YouTube-related articles to ensure sanity-check coverage."""
    articles = []
    url = f"{YOUTUBE_SEARCH_URL}?query=YouTube&per_page={PER_PAGE}"
    headers = {"User-Agent": "KB-Sync-Bot/1.0"}

    while url and len(articles) < limit:
        print(f"[YouTube] Fetching: {url}")
        resp = requests.get(url, headers=headers, timeout=15)
        resp.raise_for_status()
        data = resp.json()

        batch = data.get("results", [])
        if not batch:
            break

        for item in batch:
            if item.get("draft"):
                continue
            articles.append(item)
            if len(articles) >= limit:
                break

        url = data.get("next_page")

    return articles


def load_existing_state() -> dict:
    if STATE_PATH.exists():
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    return {}


def run_scraper() -> int:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Load existing state so _meta, uploaded_hash, and remote_doc_name are preserved
    state = load_existing_state()

    # Merge both sources and deduplicate by article ID
    merged_by_id: dict[str, dict] = {}
    for item in fetch_general_articles() + fetch_youtube_articles():
        article_id = str(item["id"])
        if article_id not in merged_by_id:
            merged_by_id[article_id] = item

    print(f"[SCRAPER] Unique articles fetched: {len(merged_by_id)}")

    saved_count = 0
    for article_id, article in merged_by_id.items():
        title = article.get("title", "Untitled").strip()
        html_url = article.get("html_url", "")
        updated_at = article.get("updated_at", "")
        labels = article.get("label_names") or []
        raw_body = article.get("body", "")

        body_md = clean_html_to_markdown(raw_body)
        if not body_md:
            continue

        filename = f"{slugify(title)}.md"
        filepath = OUTPUT_DIR / filename

        tags_line = f"Tags: {', '.join(labels)}\n" if labels else ""
        full_markdown = (
            f"# {title}\n\n"
            f"Article URL: {html_url}\n"
            f"Updated At: {updated_at}\n"
            f"{tags_line}\n"
            f"---\n\n"
            f"{body_md}\n"
        )

        with open(filepath, "w", encoding="utf-8") as f:
            f.write(full_markdown)

        # Preserve prior upload metadata (uploaded_hash, remote_doc_name)
        existing_entry = state.get(article_id, {})
        existing_entry.update(
            {
                "id": article_id,
                "title": title,
                "slug": filename,
                "html_url": html_url,
                "updated_at": updated_at,
                "hash": compute_hash(full_markdown),
            }
        )
        state[article_id] = existing_entry
        saved_count += 1

    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)

    print(f"[SCRAPER] Saved {saved_count} Markdown files to '{OUTPUT_DIR}'.")
    print(f"[SCRAPER] Updated state metadata in '{STATE_PATH}'.")
    return saved_count


if __name__ == "__main__":
    run_scraper()