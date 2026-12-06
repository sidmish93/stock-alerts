"""Headline behind a 5% move, from the six papers the deal bot already reads.

CNBC TV18, Moneycontrol, NDTV Profit, Economic Times and its verticals,
Business Standard, and Mint. Their own sitemaps and recent feeds, not a
search engine, and not the deal bot's IPO filter: a results item or an order
is the usual reason a stock moves.

The price alert and the shareholder note are sent first, by the watcher. This
module only decides the later message. The same story on two papers is one
message. The link is the earliest paper; the others are named on one line.
"""

from __future__ import annotations

import datetime
import email.utils
import html
import re
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from difflib import SequenceMatcher

from . import market_hours
from .config import NEWS_STORY_CAP, REQUEST_TIMEOUT
from .http import get_text

IST = market_hours.IST

# Same publications as the deal bot. Bing is left out: there it is only a
# backup and it runs behind the papers' own lists.
ET_VERTICALS = (
    "auto", "chemicals", "energy", "bfsi", "cfo", "ciso", "realty", "pharma",
    "infra", "telecom", "manufacturing", "government", "legal", "health",
    "cio", "retail", "hospitality", "travel", "agriculture", "electronics",
    "sustainability",
)

_DROP_NAME = {
    "limited", "ltd", "pvt", "private", "industries", "industry", "company",
    "co", "corp", "corporation", "india", "indian", "the", "of", "and", "group",
}
# Words that describe the price itself. A headline with nothing else left is
# the move, not the reason for it.
_ECHO = {
    "share", "shares", "stock", "stocks", "price", "prices", "trading",
    "rise", "rises", "rose", "rising", "rally", "rallies", "rallied",
    "jump", "jumps", "jumped", "surge", "surges", "surged",
    "fall", "falls", "fell", "slide", "slides", "slid", "slump", "slumps",
    "gain", "gains", "gained", "drop", "drops", "dropped",
    "climb", "climbs", "climbed", "higher", "lower", "up", "down",
    "percent", "rs", "rupee", "rupees", "crore", "crores", "cr", "lakh",
    "pc", "pct", "intraday", "nse", "bse", "today", "stock",
}
_WRAP = re.compile(
    r"\b("
    r"top gainers|top losers|buzzing stocks|stocks to buy|stocks to watch|"
    r"these stocks|stocks that|gainers and losers|"
    r"\d+ stocks|stocks rally|stocks jump|stocks surge|stocks fall|"
    r"stocks slide|stocks rise|stocks drop|rally up to|rise up to|"
    r"fall up to|slide up to"
    r")\b",
    re.I,
)
_STOP = {
    "a", "an", "the", "of", "and", "to", "for", "in", "on", "from", "with",
    "after", "as", "its", "it", "at", "by", "be", "is", "are", "that", "this",
    "into", "over", "via", "will", "has", "have",
}
_SPACE = re.compile(r"\s+")
_TOKEN = re.compile(r"[a-z0-9]+")
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


@dataclass(frozen=True)
class Headline:
    title: str
    source: str
    url: str
    published: datetime.datetime


@dataclass(frozen=True)
class Residue:
    text: str
    numbers: tuple[str, ...]


@dataclass(frozen=True)
class Story:
    title: str
    source: str
    url: str
    published: datetime.datetime
    also: tuple[str, ...]
    residue: Residue


@dataclass(frozen=True)
class NewsAction:
    symbol: str
    kind: str
    text: str
    record: dict | None = None


def previous_close(now: datetime.datetime) -> datetime.datetime:
    """Close of the session before `now`. Headlines older than that are stale."""
    day = now.date() - datetime.timedelta(days=1)
    for _ in range(14):
        if market_hours.is_trading_day(day):
            return datetime.datetime.combine(day, market_hours.CLOSE_TIME, tzinfo=IST)
        day -= datetime.timedelta(days=1)
    return now - datetime.timedelta(days=3)


def match_phrases(symbol: str, name: str) -> tuple[str, ...]:
    """Phrases that mean this company. A short ticker is not one of them.

    NSE the company is 'national stock exchange'. A bare NSE is every market
    story on the six papers, so a symbol shorter than five letters is ignored.
    """
    raw = _TOKEN.findall((name or "").lower())
    words = [word for word in raw if word not in _DROP_NAME and len(word) >= 3]
    found: list[str] = []
    if len(words) >= 2:
        found.append(" ".join(words[:2]))
        if len(words) >= 3:
            found.append(" ".join(words))
    elif len(words) == 1 and len(words[0]) >= 4:
        found.append(words[0])
    if not found and raw:
        phrase = " ".join(raw)
        if len(phrase) >= 4:
            found.append(phrase)
    ticker = (symbol or "").lower()
    if len(ticker) >= 5 and ticker.isalpha():
        found.append(ticker)
    return tuple(dict.fromkeys(found))


def mentions(title: str, phrases: tuple[str, ...]) -> bool:
    hay = f" {' '.join(_TOKEN.findall((title or '').lower()))} "
    return any(f" {phrase} " in hay for phrase in phrases)


def is_wrap(title: str) -> bool:
    """A roundup that lists the move. It does not explain it."""
    return bool(_WRAP.search(title or ""))


def residue(title: str, phrases: tuple[str, ...]) -> Residue:
    """Headline with the company, the paper-noise and the price words removed."""
    text = (title or "").lower().replace("₹", " ").replace("%", " ")
    for phrase in sorted(phrases, key=len, reverse=True):
        text = text.replace(phrase, " ")
    numbers = tuple(_NUMBER.findall(text))
    words = [
        word for word in _TOKEN.findall(text)
        if word not in _ECHO and word not in _STOP and not word.isdigit() and len(word) > 1
    ]
    return Residue(" ".join(words), numbers)


def is_price_echo(title: str, phrases: tuple[str, ...]) -> bool:
    return not residue(title, phrases).text


def same_story(left: Residue, right: Residue) -> bool:
    """True when two headlines are one event worded twice.

    A different rupee or percent figure is a different event. Shared wording
    is what catches 'wins a Rs 500 crore deal' and 'bags Rs 500 crore contract'.
    """
    if left.numbers and right.numbers and set(left.numbers) != set(right.numbers):
        smaller, larger = sorted((set(left.numbers), set(right.numbers)), key=len)
        if not smaller <= larger:
            return False
    if not left.text or not right.text:
        return False
    return SequenceMatcher(None, left.text, right.text).ratio() >= 0.42


def stories_for(
    headlines: list[Headline],
    symbol: str,
    name: str,
    since: datetime.datetime,
    already: list[dict],
    room: int,
) -> list[Story]:
    """Distinct stories about this company, oldest first, at most `room`."""
    if room <= 0:
        return []
    phrases = match_phrases(symbol, name)
    if not phrases:
        return []
    chosen: list[Headline] = []
    for item in headlines:
        if item.published < since:
            continue
        if not mentions(item.title, phrases) or is_wrap(item.title):
            continue
        if is_price_echo(item.title, phrases):
            continue
        chosen.append(item)
    chosen.sort(key=lambda item: item.published)

    clusters: list[list[tuple[Headline, Residue]]] = []
    for item in chosen:
        mark = residue(item.title, phrases)
        placed = False
        for cluster in clusters:
            if same_story(mark, cluster[0][1]):
                cluster.append((item, mark))
                placed = True
                break
        if not placed:
            clusters.append([(item, mark)])

    fresh: list[Story] = []
    for cluster in clusters:
        primary, mark = cluster[0]
        if _already(primary.url, mark, already):
            continue
        seen_sources = []
        for item, _mark in cluster[1:]:
            if item.source != primary.source and item.source not in seen_sources:
                seen_sources.append(item.source)
        fresh.append(
            Story(
                title=primary.title,
                source=primary.source,
                url=primary.url,
                published=primary.published,
                also=tuple(seen_sources),
                residue=mark,
            )
        )
    fresh.sort(key=lambda story: story.published)
    return fresh[-room:]


def plan(
    headlines: list[Headline],
    symbol: str,
    name: str,
    since: datetime.datetime,
    already: list[dict],
    cap: int = NEWS_STORY_CAP,
) -> list[NewsAction]:
    """Stories to send for one name. No headline means no message."""
    room = cap - sum(1 for item in already if item.get("symbol") == symbol)
    found = stories_for(headlines, symbol, name, since, already, max(0, room))
    return [
        NewsAction(symbol, "story", format_story(symbol, story), _record(symbol, story))
        for story in found
    ]


def format_story(symbol: str, story: Story) -> str:
    lines = [
        f"<b>{html.escape(symbol)}</b>",
        html.escape(story.title),
        f"{html.escape(story.source)} | {_clock(story.published)}",
        html.escape(story.url),
    ]
    if story.also:
        lines.append("Also on " + ", ".join(html.escape(name) for name in story.also))
    return "\n".join(lines)


def fetch_headlines(now: datetime.datetime | None = None) -> list[Headline]:
    """Every recent headline the six papers list. A failed feed is skipped."""
    jobs = _jobs(now or market_hours.now_ist())
    found: list[Headline] = []
    pool = ThreadPoolExecutor(max_workers=8)
    try:
        futures = [pool.submit(_read_job, job) for job in jobs]
        for future in futures:
            try:
                found.extend(future.result(timeout=REQUEST_TIMEOUT + 5))
            except Exception:
                continue
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    seen: set[str] = set()
    unique: list[Headline] = []
    for item in found:
        if item.url in seen:
            continue
        seen.add(item.url)
        unique.append(item)
    return unique


def _already(url: str, mark: Residue, already: list[dict]) -> bool:
    for item in already:
        if item.get("url") == url:
            return True
        prior = Residue(str(item.get("words") or ""), tuple(item.get("numbers") or ()))
        if same_story(mark, prior):
            return True
    return False


def _record(symbol: str, story: Story) -> dict:
    return {
        "symbol": symbol,
        "url": story.url,
        "title": story.title,
        "words": story.residue.text,
        "numbers": list(story.residue.numbers),
    }


def _clock(when: datetime.datetime) -> str:
    local = when.astimezone(IST)
    hour = local.strftime("%I").lstrip("0") or "12"
    ampm = local.strftime("%p") or ("AM" if local.hour < 12 else "PM")
    return f"{local:%d %b}, {hour}:{local:%M} {ampm} IST"


def _jobs(now: datetime.datetime) -> list[tuple[str, str, str, str]]:
    jobs = [
        ("CNBC TV18", "cnbctv18.com", "https://www.cnbctv18.com/commonfeeds/v1/cne/sitemap/google-news.xml", "news"),
        ("CNBC TV18", "cnbctv18.com", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/latest.xml", "rss"),
        ("Moneycontrol", "moneycontrol.com", "https://www.moneycontrol.com/news/news-sitemap.xml", "news"),
        ("NDTV Profit", "ndtvprofit.com", "https://www.ndtvprofit.com/news_sitemap.xml", "news"),
        ("Economic Times", "economictimes.indiatimes.com", "https://economictimes.indiatimes.com/etstatic/sitemaps/et/news/sitemap-today.xml", "news"),
        ("Economic Times", "economictimes.indiatimes.com", "https://economictimes.indiatimes.com/etstatic/sitemaps/et/news/sitemap-yesterday.xml", "news"),
        ("Business Standard", "business-standard.com", "https://www.business-standard.com/sitemap/news-sitemap.xml", "news"),
        ("Mint", "livemint.com", "https://www.livemint.com/sitemap/today.xml", "news"),
        ("Mint", "livemint.com", "https://www.livemint.com/sitemap/yesterday.xml", "news"),
    ]
    for shift in (0, 1):
        day = (now.astimezone(IST) - datetime.timedelta(days=shift)).date()
        jobs.append((
            "NDTV Profit",
            "ndtvprofit.com",
            f"https://www.ndtvprofit.com/sitemap/sitemap-daily-{day.isoformat()}.xml",
            "listed",
        ))
    for name in ET_VERTICALS:
        host = f"https://{name}.economictimes.indiatimes.com"
        jobs.append((
            "Economic Times",
            "economictimes.indiatimes.com",
            f"{host}/jcms-sitemaps/{name}/48hours/sitemap-48hours.xml",
            "news",
        ))
        jobs.append((
            "Economic Times",
            "economictimes.indiatimes.com",
            f"{host}/rss/recentstories",
            "rss",
        ))
    return jobs


def _read_job(job: tuple[str, str, str, str]) -> list[Headline]:
    label, domain, url, kind = job
    payload = get_text(url, attempts=1)
    entries = _entries(payload, kind)
    found = []
    for title, link, published in entries:
        if not title or not link or published is None or not _on_source(link, domain):
            continue
        found.append(Headline(title=title, source=label, url=link.split("?")[0], published=published))
    return found


def _entries(payload: str, kind: str) -> list[tuple[str, str, datetime.datetime | None]]:
    if kind == "rss":
        return _rss_entries(payload)
    titled = _sitemap_entries(payload)
    if titled or kind == "news":
        return titled
    return _listed_entries(payload)


def _sitemap_entries(payload: str) -> list[tuple[str, str, datetime.datetime | None]]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        return []
    entries = []
    for node in root.iter():
        if not node.tag.endswith("url"):
            continue
        link = ""
        title = ""
        published = None
        for child in node.iter():
            name = child.tag.rsplit("}", 1)[-1]
            text = _clean(child.text)
            if name == "loc" and _is_article(text) and not link:
                link = text
            elif name == "title" and text and not title:
                title = text
            elif name == "publication_date" and text and published is None:
                published = _iso(text)
        if link and title:
            entries.append((title, link, published))
    return entries


def _listed_entries(payload: str) -> list[tuple[str, str, datetime.datetime | None]]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        return []
    entries = []
    for node in root.iter():
        if not node.tag.endswith("url"):
            continue
        link = ""
        published = None
        for child in list(node):
            name = child.tag.rsplit("}", 1)[-1]
            text = _clean(child.text)
            if name == "loc" and text.startswith("http") and not link:
                link = text
            elif name == "lastmod" and text and published is None:
                published = _iso(text)
        if link and _is_article(link):
            entries.append((_title_from_slug(link), link, published))
    return entries


def _rss_entries(payload: str) -> list[tuple[str, str, datetime.datetime | None]]:
    try:
        root = ET.fromstring(payload)
    except ET.ParseError:
        return []
    entries = []
    for item in root.iter():
        if not item.tag.endswith("item"):
            continue
        title = link = ""
        published = None
        for child in list(item):
            name = child.tag.rsplit("}", 1)[-1]
            text = _clean(child.text)
            if name == "title" and text and not title:
                title = text
            elif name in {"link", "guid"} and text.startswith("http") and not link:
                link = text
            elif name == "pubDate" and text and published is None:
                published = _rfc(text)
        if title and link:
            entries.append((title, link, published))
    return entries


def _title_from_slug(url: str) -> str:
    slug = (url or "").rstrip("/").rsplit("/", 1)[-1]
    slug = re.sub(r"-\d{5,}$", "", slug)
    text = _SPACE.sub(" ", slug.replace("-", " ")).strip()
    if not text:
        return ""
    return text[0].upper() + text[1:]


def _on_source(url: str, domain: str) -> bool:
    host = url.split("/")[2].lower() if url.startswith("http") else ""
    if host.startswith("www."):
        host = host[4:]
    return host == domain or host.endswith("." + domain)


def _is_article(url: str) -> bool:
    path = (url or "").lower().split("?", 1)[0]
    return path.startswith("http") and not path.endswith(
        (".jpg", ".jpeg", ".png", ".webp", ".gif", ".svg", ".xml")
    )


def _clean(value: str | None) -> str:
    if not value:
        return ""
    return _SPACE.sub(" ", html.unescape(value)).strip()


def _iso(raw: str) -> datetime.datetime | None:
    try:
        parsed = datetime.datetime.fromisoformat(raw.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed


def _rfc(raw: str) -> datetime.datetime | None:
    try:
        parsed = email.utils.parsedate_to_datetime(raw)
    except (TypeError, ValueError, IndexError):
        return None
    if parsed is None:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed
