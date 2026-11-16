"""Read the sources: a public Telegram channel preview, WordPress RSS feeds and article pages.

Everything downloaded here is untrusted text. It is only parsed and matched against
rules; nothing in it is executed or followed.
"""
from __future__ import annotations

import html
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

USER_AGENT = "Mozilla/5.0 (compatible; personal-scholarship-checker/1.0; one run a day)"
CONTENT_ENCODED = "{http://purl.org/rss/1.0/modules/content/}encoded"
MAX_TEXT_CHARS = 60_000


@dataclass
class Post:
    key: str  # stable id used to remember which posts were already reported
    title: str
    url: str
    text: str = ""  # plain text the eligibility rules read
    categories: list[str] = field(default_factory=list)
    headlines: list[str] = field(default_factory=list)  # Telegram first lines
    published: str = ""  # ISO 8601, may be empty
    sources: list[str] = field(default_factory=list)
    aliases: list[str] = field(default_factory=list)  # other keys of the same opportunity


def fetch(url: str, timeout: int = 30, retries: int = 2) -> str:
    """Download a page as text, retrying briefly on network errors and server errors."""
    last_error: Exception | None = None
    for attempt in range(retries + 1):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(request, timeout=timeout) as response:
                charset = response.headers.get_content_charset() or "utf-8"
                return response.read().decode(charset, errors="replace")
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code < 500:  # a 4xx answer will not change on retry
                break
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
        if attempt < retries:
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"could not download {url}: {last_error}")


def normalize_url(url: str) -> str:
    """One key per link: https, no 'www.', no query, fragment or trailing slash."""
    parts = urllib.parse.urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    return urllib.parse.urlunsplit(("https", host, path, "", ""))


def _title_key(title: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", title.lower()))


def html_to_text(fragment: str) -> str:
    """Turn an HTML fragment into readable plain text, keeping line breaks."""
    fragment = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", fragment)
    fragment = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>|</div>|</tr>", "\n", fragment)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    text = html.unescape(fragment)
    lines = (re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines())
    return "\n".join(line for line in lines if line)[:MAX_TEXT_CHARS]


def _first_line(text: str) -> str:
    for line in text.splitlines():
        line = line.strip()
        if line and not line.lower().startswith(("link:", "http")):
            return line[:200]
    return ""


def telegram_post_numbers(page: str) -> list[int]:
    """Message numbers on a channel preview page, used to load the previous page."""
    return [int(n) for n in re.findall(r'data-post="[^"/]+/(\d+)"', page)]


def parse_telegram(page: str, channel: str) -> list[Post]:
    """Parse the public preview page https://t.me/s/<channel> (about 20 posts, no login)."""
    posts: list[Post] = []
    for chunk in re.split(r'(?=<div class="tgme_widget_message_wrap)', page)[1:]:
        post_id = re.search(r'data-post="([^"]+)"', chunk)
        if not post_id:
            continue
        body = re.search(r'<div class="tgme_widget_message_text[^"]*"[^>]*>(.*?)</div>', chunk, re.S)
        body_html = body.group(1) if body else ""
        text = html_to_text(body_html)
        links = [html.unescape(h) for h in re.findall(r'href="([^"]+)"', body_html)]
        preview = re.search(r'class="tgme_widget_message_link_preview" href="([^"]+)"', chunk)
        if preview:
            links.append(html.unescape(preview.group(1)))
        links = [link for link in links if link.startswith("http") and "//t.me/" not in link]
        stamp = re.search(r'<time datetime="([^"]+)"', chunk)
        headline = _first_line(text)
        url = links[0] if links else f"https://t.me/{post_id.group(1)}"
        posts.append(
            Post(
                key=normalize_url(url) if links else f"telegram:{post_id.group(1)}",
                title=headline or f"Telegram post {post_id.group(1)}",
                url=url,
                text=text,
                headlines=[headline] if headline else [],
                published=stamp.group(1) if stamp else "",
                sources=[f"telegram:{channel}"],
            )
        )
    return posts


def parse_rss(xml_text: str, feed_url: str) -> list[Post]:
    """Parse a WordPress RSS feed; content:encoded carries the full article text."""
    # ElementTree does not resolve external entities, and the expat bundled with current
    # Python limits entity expansion, so a hostile feed cannot exhaust memory.
    root = ET.fromstring(xml_text)
    posts: list[Post] = []
    for item in root.iter("item"):
        link = (item.findtext("link") or "").strip()
        if not link:
            continue
        published = ""
        raw_date = item.findtext("pubDate")
        if raw_date:
            try:
                published = parsedate_to_datetime(raw_date).isoformat()
            except (TypeError, ValueError):
                published = ""
        body = item.findtext(CONTENT_ENCODED) or item.findtext("description") or ""
        posts.append(
            Post(
                key=normalize_url(link),
                title=html.unescape((item.findtext("title") or "").strip()) or link,
                url=link,
                text=html_to_text(body),
                categories=[html.unescape(c.text.strip()) for c in item.findall("category") if c.text],
                published=published,
                sources=[f"rss:{feed_url}"],
            )
        )
    return posts


def extract_article_text(page: str) -> tuple[str, str]:
    """Return (title, main text) of an article page; falls back to the whole page body."""
    title_match = re.search(r'<meta property="og:title" content="([^"]+)"', page)
    title = html.unescape(title_match.group(1)) if title_match else ""
    start = page.find('data-widget_type="theme-post-content.default"')  # Elementor (WordPress) theme
    if start != -1:
        end = page.find('data-widget_type="', start + 10)
        main = page[start: end if end != -1 else len(page)]
    else:
        body = re.search(r"(?is)<body\b.*?</body>", page)
        main = body.group(0) if body else page
        main = re.sub(r"(?is)<(nav|header|footer|aside|form)\b.*?</\1>", " ", main)
    return title, html_to_text(main)


def _absorb(main: Post, extra: Post) -> None:
    main.headlines = list(dict.fromkeys(main.headlines + extra.headlines))
    main.sources = list(dict.fromkeys(main.sources + extra.sources))
    main.categories = list(dict.fromkeys(main.categories + extra.categories))
    main.aliases = list(dict.fromkeys(main.aliases + extra.aliases + ([extra.key] if extra.key != main.key else [])))
    if len(extra.text) > len(main.text):
        main.text = extra.text


def merge_posts(posts: list[Post]) -> list[Post]:
    """Combine copies of the same opportunity: first by link, then by identical title.

    A Telegram post sometimes links straight to an application form while the website
    article has the same title, so the title pass catches what the link pass misses.
    """
    by_key: dict[str, Post] = {}
    for post in posts:
        existing = by_key.get(post.key)
        if existing is None:
            by_key[post.key] = post
            continue
        main, extra = (post, existing) if post.categories and not existing.categories else (existing, post)
        _absorb(main, extra)
        by_key[post.key] = main

    articles = {_title_key(p.title): p for p in by_key.values() if p.categories}
    merged: list[Post] = []
    for post in by_key.values():
        if not post.categories:
            twin = next((articles[k] for k in map(_title_key, [post.title, *post.headlines]) if k in articles), None)
            if twin is not None:
                _absorb(twin, post)
                continue
        merged.append(post)
    return merged


def collect(config: dict) -> tuple[list[Post], list[str]]:
    """Read every configured source. Returns the merged posts and a list of problems to report."""
    posts: list[Post] = []
    problems: list[str] = []
    sources = config.get("sources", {})
    pages = max(1, int(config.get("telegram_pages", 2)))
    for channel in sources.get("telegram_channels", []):
        url = f"https://t.me/s/{channel}"
        found: list[Post] = []
        try:
            for _ in range(pages):
                page = fetch(url)
                found += parse_telegram(page, channel)
                numbers = telegram_post_numbers(page)
                if not numbers:
                    break
                url = f"https://t.me/s/{channel}?before={min(numbers)}"
            if not found:
                problems.append(f"Telegram @{channel}: found no posts (the page layout may have changed)")
        except Exception as exc:  # one broken source must not stop the others
            problems.append(f"Telegram @{channel}: {exc}")
        posts += found
    for feed in sources.get("rss_feeds", []):
        try:
            found = parse_rss(fetch(feed), feed)
            if not found:
                problems.append(f"Feed {feed}: found no posts")
            posts += found
        except Exception as exc:
            problems.append(f"Feed {feed}: {exc}")
    return merge_posts(posts), problems
