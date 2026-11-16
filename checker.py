"""Daily scholarship checker: read new posts, sort them with your rules, send a Telegram summary.

Usage:
  python checker.py                 normal run (needs TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID)
  python checker.py --dry-run       print the summary instead of sending it; saves nothing
  python checker.py --mark-all-seen remember everything visible now without sending anything
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import notify
import rules
import sources

ROOT = Path(__file__).resolve().parent
CONFIG_FILE = ROOT / "config.json"
STATE_FILE = ROOT / "state" / "seen.json"
REPORTS_DIR = ROOT / "reports"
MAX_REMEMBERED = 5000
ORDER = {rules.WORTH: 0, rules.MAYBE: 1, rules.SKIP: 2}


def load_json(path: Path, default):
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, indent=1, ensure_ascii=False, sort_keys=True), encoding="utf-8")
    temporary.replace(path)


def remember(seen: dict[str, str], posts: list[sources.Post], now: datetime) -> None:
    for post in posts:
        for key in (post.key, *post.aliases):
            seen[key] = now.date().isoformat()


def enrich(posts: list[sources.Post], config: dict, notes: list[str]) -> None:
    """Open the linked page for posts that only have the short Telegram text."""
    domains = [d.lower() for d in config.get("article_domains", [])]
    budget = int(config.get("max_article_fetches", 50))
    read_external = bool(config.get("read_external_pages", True))
    for post in posts:
        if budget <= 0:
            notes.append("Reached max_article_fetches; some posts were judged on their Telegram text only.")
            return
        if post.categories or not post.url.startswith("http") or "//t.me/" in post.url:
            continue  # RSS posts already carry the full article
        host = urllib.parse.urlsplit(post.url).netloc.lower()
        is_article = any(host == d or host.endswith("." + d) for d in domains)
        if not is_article and not read_external:
            continue
        budget -= 1
        try:
            page = sources.fetch(post.url, retries=1)
        except Exception as exc:  # judge on the Telegram text instead
            notes.append(f"Could not open {post.url}: {exc}")
            continue
        title, text = sources.extract_article_text(page)
        if text:
            post.text = f"{post.text}\n{text}"
        if title and is_article:
            post.title = title
        time.sleep(1)


def write_report(now: datetime, results, problems: list[str], notes: list[str]) -> Path:
    """Append this run to reports/YYYY-MM-DD.md (a full record, including skipped posts)."""
    REPORTS_DIR.mkdir(exist_ok=True)
    path = REPORTS_DIR / f"{now.date().isoformat()}.md"
    counts = {bucket: sum(1 for _, v in results if v.bucket == bucket) for bucket in ORDER}
    lines = [
        f"# Scholarship check, {now.strftime('%Y-%m-%d %H:%M')} (UTC{now.strftime('%z')[:3]})",
        "",
        f"New posts: {len(results)} · worth checking: {counts[rules.WORTH]} · "
        f"have a look: {counts[rules.MAYBE]} · skipped: {counts[rules.SKIP]}",
    ]
    titles = {rules.WORTH: "Worth checking", rules.MAYBE: "Have a look", rules.SKIP: "Skipped"}
    for bucket, heading in titles.items():
        chosen = [(p, v) for p, v in results if v.bucket == bucket]
        if not chosen:
            continue
        lines += ["", f"## {heading}"]
        for post, verdict in chosen:
            lines += ["", f"### [{post.title}]({post.url})"]
            if post.published:
                lines.append(f"- Published: {post.published[:10]}")
            for label, values in (("Skipped because", verdict.skip_reasons), ("Good signs", verdict.good_signs),
                                  ("Warnings", verdict.warnings)):
                if values:
                    lines.append(f"- {label}: {'; '.join(values)}")
    for heading, values in (("Problems reading the sources", problems), ("Notes", notes)):
        if values:
            lines += ["", f"## {heading}", ""] + [f"- {value}" for value in values]
    mode = "a" if path.exists() else "w"
    with path.open(mode, encoding="utf-8") as handle:
        handle.write(("\n\n---\n\n" if mode == "a" else "") + "\n".join(lines) + "\n")
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="print the summary; do not send or save")
    parser.add_argument("--mark-all-seen", action="store_true", help="remember current posts without sending")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    config = load_json(CONFIG_FILE, None)
    if config is None:
        print(f"Missing {CONFIG_FILE}", file=sys.stderr)
        return 2
    profile = rules.Profile(**config["profile"])
    now = datetime.now(timezone(timedelta(hours=float(config.get("utc_offset_hours", 3)))))
    state = load_json(STATE_FILE, {"seen": {}})
    seen: dict[str, str] = state.setdefault("seen", {})

    posts, problems = sources.collect(config)
    if not posts:
        print("No source could be read:\n- " + "\n- ".join(problems), file=sys.stderr)
        return 1  # a failed run makes GitHub send you an email
    new_posts = sorted(
        (p for p in posts if not any(k in seen for k in (p.key, *p.aliases))),
        key=lambda p: p.published,
        reverse=True,
    )
    print(f"Read {len(posts)} posts, {len(new_posts)} new.")

    if args.mark_all_seen:
        remember(seen, new_posts, now)
        save_json(STATE_FILE, state)
        print(f"Remembered {len(new_posts)} posts; the next run reports only newer ones.")
        return 0

    notes: list[str] = []
    enrich(new_posts, config, notes)
    results = [(post, rules.classify(post, profile, now.date())) for post in new_posts]
    results.sort(key=lambda pair: ORDER[pair[1].bucket])
    wants_message = bool(results or problems or config.get("notify_when_nothing_new", False))
    messages = notify.format_summary(results, now.strftime("%d %b %Y"), problems) if wants_message else []

    if args.dry_run:
        for message in messages:
            print("\n" + "=" * 60 + "\n" + message)
        for note in notes:
            print(f"note: {note}")
        return 0

    if messages:
        token, chat_id = os.environ.get("TELEGRAM_BOT_TOKEN"), os.environ.get("TELEGRAM_CHAT_ID")
        if not token or not chat_id:
            print("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID (see README.md).", file=sys.stderr)
            return 2
        notify.send_telegram(token, chat_id, messages)  # raises on failure, so posts stay unseen
        print(f"Sent {len(messages)} Telegram message(s).")
    if results or problems:
        print(f"Report: {write_report(now, results, problems, notes).relative_to(ROOT)}")
    remember(seen, new_posts, now)
    if len(seen) > MAX_REMEMBERED:
        newest = sorted(seen.items(), key=lambda item: item[1], reverse=True)[:MAX_REMEMBERED]
        state["seen"] = dict(newest)
    save_json(STATE_FILE, state)
    return 0


if __name__ == "__main__":
    sys.exit(main())
