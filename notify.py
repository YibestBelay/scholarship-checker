"""Format the daily summary and send it through a Telegram bot."""
from __future__ import annotations

import html
import json
import time
import urllib.error
import urllib.request

from rules import MAYBE, SKIP, WORTH

TELEGRAM_LIMIT = 3800  # Telegram allows 4,096 characters per message; keep a margin


def _text(value: str) -> str:
    """Escape text for Telegram's HTML mode (quotes stay readable outside attributes)."""
    return html.escape(value, quote=False)


def _link(title: str, url: str, limit: int = 120) -> str:
    short = title if len(title) <= limit else title[: limit - 1] + "…"
    return f'<a href="{html.escape(url, quote=True)}">{_text(short)}</a>'


def _item_block(post, verdict) -> str:
    lines = [f"• {_link(post.title, post.url)}"]
    if verdict.good_signs:
        lines.append("   + " + _text(" · ".join(verdict.good_signs)))
    for warning in verdict.warnings:
        lines.append("   ⚠ " + _text(warning))
    return "\n".join(lines)


def format_summary(results, day_label: str, problems: list[str]) -> list[str]:
    """Build the Telegram message(s) for one run. `results` is a list of (post, verdict)."""
    worth = [(p, v) for p, v in results if v.bucket == WORTH]
    maybe = [(p, v) for p, v in results if v.bucket == MAYBE]
    skipped = [(p, v) for p, v in results if v.bucket == SKIP]
    blocks = [f"<b>Scholarship check · {_text(day_label)}</b>\n{len(results)} new post(s)"]
    if worth:
        blocks.append(f"<b>✅ Worth checking ({len(worth)})</b>")
        blocks += [_item_block(p, v) for p, v in worth]
    if maybe:
        blocks.append(f"<b>❔ Have a look ({len(maybe)})</b>")
        blocks += [_item_block(p, v) for p, v in maybe]
    if skipped:
        blocks.append(f"<b>⏭ Skipped ({len(skipped)})</b>")
        blocks += [f"• {_link(p.title, p.url, 70)}: {_text('; '.join(v.skip_reasons))}" for p, v in skipped]
    if problems:
        blocks.append("<b>⚠ Problems reading the sources</b>")
        blocks += ["• " + _text(problem) for problem in problems]
    blocks.append("<i>Automatic rules can be wrong. Confirm on the official page before applying.</i>")
    return _pack(blocks)


def _pack(blocks: list[str]) -> list[str]:
    """Join blocks into messages under Telegram's size limit without splitting a block."""
    messages: list[str] = []
    current = ""
    for block in blocks:
        block = block[:TELEGRAM_LIMIT]
        candidate = f"{current}\n\n{block}" if current else block
        if len(candidate) > TELEGRAM_LIMIT and current:
            messages.append(current)
            current = block
        else:
            current = candidate
    if current:
        messages.append(current)
    return messages


def send_telegram(token: str, chat_id: str, messages: list[str]) -> None:
    """Send each message with the Bot API. Errors never include the token."""
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    for index, text in enumerate(messages):
        payload = json.dumps(
            {
                "chat_id": chat_id,
                "text": text,
                "parse_mode": "HTML",
                "link_preview_options": {"is_disabled": True},
            }
        ).encode("utf-8")
        request = urllib.request.Request(url, data=payload, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                answer = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            try:
                detail = json.loads(detail).get("description", detail)
            except ValueError:
                pass
            raise RuntimeError(f"Telegram refused message {index + 1}: HTTP {exc.code} {detail}") from None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach Telegram: {exc.reason}") from None
        if not answer.get("ok"):
            raise RuntimeError(f"Telegram refused message {index + 1}: {answer.get('description')}")
        if index + 1 < len(messages):
            time.sleep(1)
