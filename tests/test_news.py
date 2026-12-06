"""Headline follow-up: matching, and not sending the same story twice."""

import datetime
import unittest
from pathlib import Path

from alerts.news import (
    Headline,
    format_story,
    is_wrap,
    match_phrases,
    mentions,
    plan,
    previous_close,
    residue,
    same_story,
    stories_for,
    _rss_entries,
    _sitemap_entries,
)
from alerts.state import AlertLog
from alerts.universe import Watched
from alerts import market_hours

IST = market_hours.IST


def at(day, hour, minute=0):
    return datetime.datetime(2026, 11, day, hour, minute, tzinfo=IST)


def headline(title, source, url, day=20, hour=10, minute=40):
    return Headline(title, source, url, at(day, hour, minute))


TATA = Watched("TATAELXSI", "Tata Elxsi")
NSE = Watched("NSE", "National Stock Exchange", exchange="BO")


class Matching(unittest.TestCase):
    def test_the_company_name_matches_and_a_short_ticker_does_not(self):
        phrases = match_phrases("NSE", "National Stock Exchange")
        self.assertIn("national stock exchange", phrases)
        self.assertNotIn("nse", phrases)
        self.assertTrue(mentions("National Stock Exchange sets a volume record", phrases))
        self.assertFalse(mentions("NSE to tighten trading rules", phrases))

    def test_a_distinctive_ticker_matches(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        self.assertTrue(mentions("TATAELXSI wins a large deal", phrases))
        self.assertTrue(mentions("Tata Elxsi wins a large deal", phrases))

    def test_a_roundup_is_not_a_reason(self):
        self.assertTrue(is_wrap("10 stocks rally up to 6%, Tata Elxsi leads"))
        self.assertFalse(is_wrap("Tata Elxsi wins a Rs 500 crore deal"))

    def test_a_price_only_headline_has_no_story_left(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        self.assertFalse(residue("Tata Elxsi shares rally 6%", phrases).text)
        self.assertTrue(residue("Tata Elxsi wins a Rs 500 crore deal", phrases).text)


class SameStory(unittest.TestCase):
    def test_two_wordings_of_one_deal_are_the_same_story(self):
        phrases = match_phrases("TATAELXSI", "Tata Elxsi")
        one = residue("Tata Elxsi wins a Rs 500 crore deal from an European automaker", phrases)
        two = residue("Tata Elxsi bags Rs 500 crore European auto contract", phrases)
        other = residue("Tata Elxsi promoter looks to sell 2% stake", phrases)
        small = residue("Tata Elxsi wins Rs 50 crore deal", phrases)
        self.assertTrue(same_story(one, two))
        self.assertFalse(same_story(one, other))
        self.assertFalse(same_story(one, small))

    def test_three_papers_become_one_message_and_a_different_figure_stays(self):
        items = [
            headline(
                "Tata Elxsi wins a Rs 500 crore deal from an European automaker",
                "Economic Times",
                "https://economictimes.indiatimes.com/tata-elxsi-500",
                hour=10, minute=40,
            ),
            headline(
                "Tata Elxsi bags Rs 500 crore European auto contract",
                "Mint",
                "https://www.livemint.com/tata-elxsi-500",
                hour=10, minute=48,
            ),
            headline(
                "Tata Elxsi wins a Rs 500 crore deal from an European automaker",
                "CNBC TV18",
                "https://www.cnbctv18.com/tata-elxsi-500",
                hour=10, minute=55,
            ),
            headline(
                "Tata Elxsi wins Rs 50 crore deal",
                "Business Standard",
                "https://www.business-standard.com/tata-elxsi-50",
                hour=11, minute=5,
            ),
        ]
        found = stories_for(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2)
        self.assertEqual(len(found), 2)
        self.assertEqual(found[0].source, "Economic Times")
        self.assertEqual(found[0].also, ("Mint", "CNBC TV18"))
        self.assertEqual(found[1].source, "Business Standard")
        self.assertEqual(found[1].also, ())
        text = format_story("TATAELXSI", found[0])
        self.assertIn("Economic Times | 20 Nov, 10:40 AM IST", text)
        self.assertIn("Also on Mint, CNBC TV18", text)
        self.assertIn("https://economictimes.indiatimes.com/tata-elxsi-500", text)
        self.assertNotIn("livemint", text)

    def test_a_reprint_is_not_sent_again(self):
        first = stories_for(
            [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a")],
            "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2,
        )
        record = {
            "symbol": "TATAELXSI",
            "url": first[0].url,
            "words": first[0].residue.text,
            "numbers": list(first[0].residue.numbers),
        }
        again = [
            headline("Tata Elxsi bags Rs 500 crore European auto contract", "Mint", "https://www.livemint.com/b", minute=50),
        ]
        self.assertEqual(
            stories_for(again, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [record], room=2),
            [],
        )

    def test_a_roundup_and_a_bare_percent_are_dropped(self):
        items = [
            headline("10 stocks rally up to 6%, Tata Elxsi leads", "Mint", "https://www.livemint.com/wrap"),
            headline("Tata Elxsi shares rally 6%", "Economic Times", "https://economictimes.indiatimes.com/echo"),
        ]
        self.assertEqual(stories_for(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2), [])


class WhenToSend(unittest.TestCase):
    def test_no_headline_sends_nothing(self):
        self.assertEqual(plan([], "TATAELXSI", "Tata Elxsi", at(19, 15, 30), []), [])

    def test_a_story_is_sent_when_one_is_there(self):
        items = [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a", hour=11, minute=16)]
        actions = plan(items, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [])
        self.assertEqual([item.kind for item in actions], ["story"])

    def test_a_second_different_story_can_follow(self):
        first = stories_for(
            [headline("Tata Elxsi wins a Rs 500 crore deal from an European automaker", "Economic Times", "https://economictimes.indiatimes.com/a", hour=10)],
            "TATAELXSI", "Tata Elxsi", at(19, 15, 30), [], room=2,
        )[0]
        already = [{
            "symbol": "TATAELXSI",
            "url": first.url,
            "words": first.residue.text,
            "numbers": list(first.residue.numbers),
        }]
        later = [headline("Tata Elxsi promoter looks to sell 2% stake", "Business Standard", "https://www.business-standard.com/stake", hour=14, minute=40)]
        actions = plan(later, "TATAELXSI", "Tata Elxsi", at(19, 15, 30), already)
        self.assertEqual(len(actions), 1)
        self.assertIn("2% stake", actions[0].text)
        self.assertNotIn("500", actions[0].text)

    def test_the_window_opens_at_the_previous_close(self):
        self.assertEqual(previous_close(at(20, 11, 0)), at(19, 15, 30))
        self.assertEqual(previous_close(at(23, 10, 0)), at(20, 15, 30))


class Parsing(unittest.TestCase):
    def test_a_news_sitemap_keeps_the_headline_and_the_clock(self):
        payload = """<?xml version="1.0" encoding="UTF-8"?>
        <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"
                xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">
          <url>
            <loc>https://economictimes.indiatimes.com/markets/tata-elxsi-deal</loc>
            <news:news>
              <news:publication_date>2026-11-20T10:40:00+05:30</news:publication_date>
              <news:title>Tata Elxsi wins a Rs 500 crore deal</news:title>
            </news:news>
          </url>
        </urlset>
        """
        title, link, published = _sitemap_entries(payload)[0]
        self.assertEqual(title, "Tata Elxsi wins a Rs 500 crore deal")
        self.assertTrue(link.endswith("tata-elxsi-deal"))
        self.assertEqual(published, at(20, 10, 40))

    def test_an_rss_item_is_read(self):
        payload = """<?xml version="1.0"?>
        <rss><channel>
          <item>
            <title>Tata Elxsi bags Rs 500 crore contract</title>
            <link>https://www.livemint.com/companies/tata-elxsi</link>
            <pubDate>Fri, 20 Nov 2026 10:48:00 +0530</pubDate>
          </item>
        </channel></rss>
        """
        title, link, published = _rss_entries(payload)[0]
        self.assertEqual(title, "Tata Elxsi bags Rs 500 crore contract")
        self.assertEqual(published, at(20, 10, 48))
        self.assertTrue(link.startswith("https://www.livemint.com/"))


class State(unittest.TestCase):
    def setUp(self):
        self.path = Path(__file__).resolve().parent / "_news_state.json"
        self.path.unlink(missing_ok=True)

    def tearDown(self):
        self.path.unlink(missing_ok=True)

    def test_waiting_is_remembered_and_a_new_day_clears_it(self):
        log = AlertLog(path=self.path)
        log.start_day(datetime.date(2026, 11, 20))
        log.shared.append("TATAELXSI")
        log.note_news("TATAELXSI", at(20, 11, 1))
        log.news_sent.append({"symbol": "TATAELXSI", "url": "https://example.test/a", "words": "deal", "numbers": ["500"]})
        log.save()
        reopened = AlertLog(path=self.path)
        self.assertEqual(reopened.shared, ["TATAELXSI"])
        self.assertEqual(reopened.symbols_awaiting_news(), ["TATAELXSI"])
        self.assertEqual(reopened.news_count("TATAELXSI"), 1)
        reopened.start_day(datetime.date(2026, 11, 23))
        self.assertEqual(reopened.shared, [])
        self.assertEqual(reopened.news_wait, {})
        self.assertEqual(reopened.news_sent, [])

    def test_an_old_state_file_without_news_still_opens(self):
        self.path.write_text('{"day": "2026-11-20", "shared": ["TATAELXSI"]}', encoding="utf-8")
        log = AlertLog(path=self.path)
        self.assertEqual(log.shared, ["TATAELXSI"])
        self.assertEqual(log.news_wait, {})
        self.assertEqual(log.symbols_awaiting_news(), [])


class DispatchLeavesShareholdingAlone(unittest.TestCase):
    def test_news_is_not_fetched_until_a_name_is_waiting(self):
        from alerts import worker

        calls = []
        original = worker.news.fetch_headlines
        worker.news.fetch_headlines = lambda now=None: calls.append(now) or []
        try:
            log = AlertLog(path=Path("nonexistent-news"))
            log.day = "2026-11-20"
            worker._dispatch_news(log, {}, at(20, 11, 1), dry_run=True)
            self.assertEqual(calls, [])
            log.note_news("TATAELXSI", at(20, 11, 1))
            worker._dispatch_news(
                log,
                {"TATAELXSI": TATA},
                at(20, 11, 1),
                dry_run=True,
            )
            self.assertEqual(len(calls), 1)
            self.assertEqual(log.shared, [])
        finally:
            worker.news.fetch_headlines = original


if __name__ == "__main__":
    unittest.main(verbosity=2)
