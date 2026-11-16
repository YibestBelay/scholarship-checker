"""Parsing and message formatting, using small synthetic copies of the real page shapes."""
import unittest

from notify import TELEGRAM_LIMIT, format_summary
from rules import SKIP, WORTH, Verdict
from sources import Post, extract_article_text, merge_posts, normalize_url, parse_rss, parse_telegram

TELEGRAM_PAGE = """<html><body>
<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message js-widget_message"
 data-post="demo/101"><div class="tgme_widget_message_text js-message_text" dir="auto">MCW Fellowship 2027 in USA
 &amp; more<br/><br/>Link: <a href="https://scholarshipscorner.website/mcw/" target="_blank">site</a></div>
<a class="tgme_widget_message_link_preview" href="https://scholarshipscorner.website/mcw"></a>
<a class="tgme_widget_message_date" href="https://t.me/demo/101"><time datetime="2026-11-12T14:34:22+00:00">14:34</time></a>
</div></div>
<div class="tgme_widget_message_wrap js-widget_message_wrap"><div class="tgme_widget_message js-widget_message"
 data-post="demo/102"><div class="tgme_widget_message_text js-message_text" dir="auto">Good morning!</div>
</div></div></body></html>"""

FEED = """<?xml version="1.0"?><rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel><item><title>MCW Fellowship 2027</title><link>https://scholarshipscorner.website/mcw/</link>
<pubDate>Mon, 09 Nov 2026 12:35:15 +0000</pubDate><category>Leadership Programs</category>
<description>short</description><content:encoded><![CDATA[<p>Open to applicants from <b>all countries</b>.</p>]]></content:encoded>
</item></channel></rss>"""


class Parsing(unittest.TestCase):
    def test_telegram_posts(self):
        posts = parse_telegram(TELEGRAM_PAGE, "demo")
        self.assertEqual(len(posts), 2)
        first, second = posts
        self.assertEqual(first.title, "MCW Fellowship 2027 in USA")
        self.assertEqual(first.key, "https://scholarshipscorner.website/mcw")
        self.assertEqual(first.published, "2026-11-12T14:34:22+00:00")
        self.assertEqual(second.key, "telegram:demo/102")  # a post without a link keeps its Telegram id

    def test_rss_items(self):
        (item,) = parse_rss(FEED, "feed")
        self.assertEqual(item.key, "https://scholarshipscorner.website/mcw")
        self.assertIn("all countries", item.text)
        self.assertEqual(item.categories, ["Leadership Programs"])
        self.assertTrue(item.published.startswith("2026-11-09"))

    def test_merge_keeps_rss_text_and_telegram_headline(self):
        merged = merge_posts(parse_telegram(TELEGRAM_PAGE, "demo") + parse_rss(FEED, "feed"))
        mcw = next(p for p in merged if p.key.endswith("/mcw"))
        self.assertEqual(mcw.title, "MCW Fellowship 2027")
        self.assertIn("MCW Fellowship 2027 in USA", mcw.headlines)
        self.assertEqual(len(merged), 2)

    def test_normalize_url(self):
        self.assertEqual(normalize_url("HTTPS://One-Future.org/canada2027/?ref=11#x"), "https://one-future.org/canada2027")
        self.assertEqual(normalize_url("http://www.scholarshipscorner.website/yace/"),
                         normalize_url("https://scholarshipscorner.website/yace"))

    def test_same_title_with_different_links_is_one_post(self):
        telegram = Post(key="https://cognitoforms.com/form", title="London Forum 2027 in UK | 40 Seats",
                        url="https://cognitoforms.com/form", headlines=["London Forum 2027 in UK | 40 Seats"])
        article = Post(key="https://scholarshipscorner.website/london-forum", title="London Forum 2027 in UK | 40 Seats",
                       url="https://scholarshipscorner.website/london-forum", categories=["Conferences"])
        (merged,) = merge_posts([telegram, article])
        self.assertEqual(merged.key, article.key)
        self.assertIn(telegram.key, merged.aliases)  # remembered, so the form link is not reported again tomorrow

    def test_article_main_text(self):
        page = ('<meta property="og:title" content="SMART 2027"><div data-widget_type="theme-post-content.default">'
                '<p>Citizens of the United States</p></div><div data-widget_type="share-buttons.default">Share</div>')
        title, text = extract_article_text(page)
        self.assertEqual(title, "SMART 2027")
        self.assertIn("Citizens of the United States", text)
        self.assertNotIn("Share", text)


class Messages(unittest.TestCase):
    def test_escapes_and_lists_buckets(self):
        good = Post(key="a", title="A <b>&</b> fellowship", url="https://x.org/?a=1&b=2")
        bad = Post(key="b", title="Summer school", url="https://y.org")
        messages = format_summary([(good, Verdict(WORTH, good_signs=["USA"])),
                                   (bad, Verdict(SKIP, skip_reasons=["for current students only"]))], "16 Nov 2026", [])
        text = "\n".join(messages)
        self.assertIn("A &lt;b&gt;&amp;&lt;/b&gt; fellowship", text)
        self.assertIn('href="https://x.org/?a=1&amp;b=2"', text)
        self.assertIn("Worth checking (1)", text)
        self.assertIn("for current students only", text)

    def test_long_summaries_are_split(self):
        items = [(Post(key=str(i), title=f"Opportunity number {i} " * 4, url=f"https://x.org/{i}"),
                  Verdict(WORTH, good_signs=["USA", "says fully funded"])) for i in range(80)]
        messages = format_summary(items, "16 Nov 2026", [])
        self.assertGreater(len(messages), 1)
        self.assertTrue(all(len(m) <= TELEGRAM_LIMIT for m in messages))


if __name__ == "__main__":
    unittest.main()
