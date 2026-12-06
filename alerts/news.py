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
# Legal endings. Dropped even when the remaining word is too common to stand alone.
_LEGAL = {"limited", "ltd", "pvt", "private", "llp"}
# A bare noun is not a company. 'Container' is Container Corporation, 'systems'
# is R Systems, 'fintech' is PB Fintech, 'electronics' is LG Electronics.
_GENERIC_NOUN = {"container", "systems", "system", "fintech", "electronics"}
_GENERIC_BIGRAM = {
    "life insurance", "general insurance", "global health",
    "small finance", "commercial vehicle",
}
# A family name. The next word is the company: 'aditya birla' is the group,
# 'aditya birla capital' is the stock.
_TAKE_NEXT = {"aditya birla", "five star"}
# The whole name is this phrase, so it matches only in a company headline.
_WEAK_PHRASE = {"global health"}
# Tickers that are ordinary words or given names. The longer name still matches.
_NOT_TICKER = {
    "clean", "persistent", "brigade", "oil", "aye", "beta", "cub", "nse", "bse",
    "craftsman", "azad", "paras", "nuvama", "fusion", "smt", "escorts",
}
# Previous word, then following word, that mean this is not the company.
_COLLISION = {
    "reliance": (
        frozenset({"self", "cloud", "china"}),
        frozenset({"on", "infra", "infrastructure", "anil"}),
    ),
    "supreme": (
        frozenset({"jindal", "fwd", "marty", "dear"}),
        frozenset({
            "court", "courts", "movie", "leader", "leaders", "housing", "housings",
            "military", "universal", "lite", "state",
        }),
    ),
    "prestige": (frozenset({"dear"}), frozenset({"cooker", "cookers"})),
    "trent": (frozenset(), frozenset({"boult"})),
    "arvind": (
        frozenset(),
        frozenset({
            "kejriwal", "kejriwals", "krishna", "subramanian", "virmani",
            "smartspaces", "panagariya",
        }),
    ),
    "lic": (frozenset(), frozenset({"housing", "hfl"})),
    "titan": (frozenset({"moon"}), frozenset({"capital", "tencent", "tencents"})),
    "abb": (frozenset(), frozenset({"robotics"})),
}
# Same check for a phrase of more than one word.
_PHRASE_COLLISION = {
    "power grid": (
        frozenset({"national", "state", "americas", "america", "worlds", "england", "englands"}),
        frozenset({"integration"}),
    ),
    "blue star": (frozenset({"operation"}), frozenset()),
}
_DISAMBIGUATE = {
    "corporation", "company", "industries", "industry", "enterprises",
    "services", "solutions",
}
# A short symbol the papers actually print.
_ALIAS = {
    "LICI": ("lic",),
    "GICRE": ("gic re",),
    "POLICYBZR": ("policybazaar",),
}
_CUE = re.compile(
    r"\b(shares|stocks?|ltd|limited|profit|revenue|earnings|crore|results|"
    r"dividend|stake|orders?|deals?|contracts?|acquires|acquisition|subsidiary|"
    r"ceo|cfo|promoter|listing|ipo)\b",
    re.I,
)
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
    "skyrocket", "skyrockets", "skyrocketed", "slip", "slips", "slipped",
    "sensex", "nifty", "loser", "losers", "gainer", "gainers",
}
_WRAP = re.compile(
    r"\b("
    r"top gainers|top losers|buzzing stocks|stocks to buy|stocks to sell|stocks to watch|"
    r"stocks in news|stocks in focus|stock picks today|stock picks:|"
    r"top picks|top ideas|buy,? sell or hold|brokerages? radar|"
    r"brokerages prefer|live updates|who sold the most|channel checks?|"
    r"chartist|auto sales|stocks today|top loser|top gainer|"
    r"markets are falling|stock market is rising|stock radar|"
    r"stock picks(?!\s+up\b)|bank holiday|will be in focus|"
    r"stocks decline|stocks tumble|turning ex|other it stocks|"
    r"stock market today|"
    r"and more(?!\s+than\b)|other brokerages|trades cheaper than|key stocks|"
    r"top laggards|muhurat picks|stock bets|and these companies|pay commission|"
    r"and \d+ more|and \d+ others|trick or treat|halloween|multibagger stocks|"
    r"auto stocks|power stocks|indian autos|dividend stocks|"
    r"compare (?:revised|latest) rates|how to invest|"
    r"these stocks|stocks that|gainers and losers|"
    r"\d+ stocks|five stocks|stock darlings|among large caps|"
    r"stocks rally|stocks jump|stocks surge|stocks fall|stocks soar|"
    r"stocks slide|stocks rise|stocks drop|"
    r"last day to buy|dividend record date|quote of the day|proverb of the day|"
    r"market trading guide|most valued firms|the week that was|coffee craze|"
    r"\d+ videos show|transmission comparison|"
    r"among (?:over )?(?:\d+|five|six|seven|eight|nine|ten) (?:other )?(?:companies|firms|new stocks)|"
    r"among (?:companies|firms) to|among others to declare|"
    r"bought and sold by mutual funds|share price history|lottery result|"
    r"other \w+ stocks|winners losers|"
    r"highest fd interest|and other lenders|and others revise rates|other recurring deposits|"
    r"preferred bets|global top list|and other brands|"
    r"\d+ key updates|sensex falls|"
    r"\d+ other stocks"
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
# The percent move itself: 'jump 19' and 'skyrocket 20 percent' are one figure.
_MOVE_FIGURE = re.compile(
    r"\b(?:jumps?|jumped|rises?|rose|rising|rall(?:y|ies|ied)|falls?|fell|"
    r"slips?|slipped|skyrockets?|skyrocketed|surges?|surged|gains?|gained|"
    r"drops?|dropped|slumps?|slumped|climbs?|climbed)\s+"
    r"(\d+(?:\.\d+)?)(?:\s*(?:%|percent|pc))?",
    re.I,
)
_ASIDE = re.compile(
    r"\b(worked as|turned actress|delivery partner|delivery agent|(?:his|her) wedding)\b"
    r"|\bhow this \w+ built\b|\bstarted a business\b"
    r"|\bquit (?:her|his)(?: \w+){0,3} job\b|\btechie turned\b|\btechie details\b"
    r"|\bformer \w+ engineer became\b"
    r"|\bsurprises employees\b|\bwins praise from\b"
    r"|\byour child\b|\bholders approval\b"
    r"|\bmobile gym\b|\bpaper leaks\b|\belectoral roll\b"
    r"|\bkeeps his inbox\b|\bcorporator\b|\bbike ride\b"
    r"|\bluxury home deal\b|\btower deal with\b|\bboomers to millennials\b"
    r"|\bsmarter than (?:the )?market\b"
    r"|\bex\b.{0,40}\bmurder\b",
    re.I,
)
# A price move across a group. A single company's own stake sale, deal, or preview stays.
_UPTO = re.compile(r"\b(?:rally|rise|fall|slide) up to\b", re.I)
_UPTO_KEEPS = re.compile(
    r"\b(?:stakes?|acquires?|acquisition|resigns?|resignation|block deal|results preview)\b"
    r"|\bmay (?:rise|rally) up to\b",
    re.I,
)
# A former boss's new venture. Appointing that person is still the company.
_EX_CEO = re.compile(r"\bex \w+ ceo\b", re.I)
_APPOINT = re.compile(r"\b(?:appoints?|appointing|appointed|names|named)\b", re.I)
# A customer's refund fight. The company contesting the order is its own news.
_CONSUMER_COURT = re.compile(r"\bconsumer court\b", re.I)
_CONTEST = re.compile(r"\b(?:will contest|to contest|contests? the)\b", re.I)
# A roundup that puts words between 'top' or 'preferred' and 'picks'.
_TOP_LIST = re.compile(r"\b(?:top|preferred)\b.{0,48}\b(picks|bets|ideas)\b", re.I)
# 'From CEAT, Jio and 360 One to Cyient, Motilal sees up to 37%'. Three names in between.
_FROM_TO = re.compile(
    r"\bfrom\b(?:\s+\w+){3,12}\s+to\b.{0,80}\bsees up to\b",
    re.I,
)
# Three names compared in one line. Two companies in one headline still pass.
_VS_LIST = re.compile(r"\bvs\b.{0,80}\bvs\b", re.I)
# A tip column: 'Rupak De picks Laurus and Eternal for the week'.
_WEEK_PICK = re.compile(r"\bpicks\b.{0,80}\bfor the week\b", re.I)
# A grey-market horse race. 'Indo MIM IPO GMP' is still that company's own issue.
_IPO_GMP = re.compile(r"^\s*ipo gmp today\b", re.I)
# A holiday history feature, not a corporate event.
_HISTORY = re.compile(r"\bindependence day\b.{0,60}\bhistory\b", re.I)
_WHO = re.compile(r"\bwho is\b", re.I)
_ROLE = re.compile(r"\b(appoints?|appointed|names|named|director|ceo|cfo|md)\b", re.I)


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
    copies: tuple[Residue, ...] = ()
    copy_urls: tuple[str, ...] = ()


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


def _with_company_form(body: list[str], word: str) -> str:
    """'container' becomes 'container corporation'. 'r' + 'systems' stays together."""
    index = body.index(word)
    parts = []
    if index > 0 and len(body[index - 1]) <= 2:
        parts.append(body[index - 1])
    parts.append(word)
    for token in body[index + 1:]:
        if token in _DISAMBIGUATE:
            parts.append(token)
            break
        if token in {"india", "indian"}:
            continue
        break
    return " ".join(parts)


def _longer_than(body: list[str], first: str, second: str) -> str:
    """'life insurance' becomes 'life insurance corporation' when that follows.

    A short brand in front is kept too, so 'au small finance' does not match
    every small finance bank and 'zf commercial vehicle' is not every truck.
    """
    for index in range(len(body) - 1):
        if body[index] != first or body[index + 1] != second:
            continue
        parts = []
        if index > 0 and len(body[index - 1]) <= 3:
            parts.append(body[index - 1])
        parts.extend((first, second))
        label = f"{first} {second}"
        for token in body[index + 2:]:
            if token in {"india", "indian"}:
                continue
            if token in _DISAMBIGUATE or label in _TAKE_NEXT:
                parts.append(token)
                break
            break
        return " ".join(parts)
    return f"{first} {second}"


def match_phrases(symbol: str, name: str) -> tuple[str, ...]:
    """Phrases that mean this company. A short ticker is not one of them.

    NSE the company is 'national stock exchange'. A bare NSE is every market
    story on the six papers, so a symbol shorter than five letters is ignored.
    'Urban Company' is not the word urban, and 'Leap India' is not every leap.
    A single distinctive name such as Thermax still matches on its own.
    A generic noun keeps the rest of the legal name, so 'container' does not
    match a shipping box and 'fintech' does not match every fintech firm.
    """
    raw = _TOKEN.findall((name or "").lower())
    body = [word for word in raw if word not in _LEGAL and word not in {"the", "of", "and"}]
    words = [word for word in body if word not in _DROP_NAME and len(word) >= 3]
    found: list[str] = []
    if len(words) >= 2:
        bigram = " ".join(words[:2])
        # 'Mahindra & Mahindra Financial' is not the automaker's name repeated.
        if len(words) >= 3 and words[0] == words[1]:
            found.append(" ".join(words[:3]))
            if len(words) > 3:
                found.append(" ".join(words))
        elif bigram in _GENERIC_BIGRAM or bigram in _TAKE_NEXT:
            found.append(_longer_than(body, words[0], words[1]))
        else:
            found.append(bigram)
            if len(words) >= 3:
                found.append(" ".join(words))
    elif len(words) == 1:
        word = words[0]
        # 'SP Apparels' is not every apparels company. A one- or two-letter
        # prefix stays on the phrase.
        index = body.index(word)
        if index > 0 and len(body[index - 1]) <= 2:
            found.append(f"{body[index - 1]} {word}")
        # What was stripped is the rest of the name ('company', 'india'). A
        # short leftover is a common word, so the phrase keeps that rest.
        elif word in _GENERIC_NOUN or word in _NOT_TICKER:
            phrase = _with_company_form(body, word)
            if len(phrase) >= 4:
                found.append(phrase)
        elif any(token != word for token in body) and len(word) < 7:
            phrase = " ".join(body)
            if len(phrase) >= 4:
                found.append(phrase)
        elif len(word) >= 4:
            found.append(word)
    if not found and raw:
        phrase = " ".join(raw)
        if len(phrase) >= 4:
            found.append(phrase)
    ticker = (symbol or "").lower()
    if len(ticker) >= 3 and ticker.isalpha() and ticker not in _NOT_TICKER:
        found.append(ticker)
    for alias in _ALIAS.get((symbol or "").upper(), ()):
        found.append(alias)
    return tuple(dict.fromkeys(found))


def _mcx_is_a_price_board(before: str, after: str, tokens: list[str]) -> bool:
    """'Gold on MCX' is the commodity. 'MCX shares fell with gold' is the exchange."""
    del before, after
    names = set(tokens)
    commodity = {"gold", "silver", "10g", "kg"} & names
    company = {
        "shares", "share", "profit", "revenue", "earnings", "results",
        "stake", "jefferies",
    } & names
    return bool(commodity and not company)


def _blocked(phrase: str, before: str, after: str, tokens: list[str]) -> bool:
    """True when this one occurrence is not the company."""
    guard = _COLLISION.get(phrase) or _PHRASE_COLLISION.get(phrase)
    if guard is not None:
        blocked_before, blocked_after = guard
        if before in blocked_before or after in blocked_after:
            return True
    if phrase == "cummins":
        return "india" not in {before, after}
    if phrase == "siemens" and after in {"energy", "gamesa"}:
        return True
    if phrase == "mcx" and _mcx_is_a_price_board(before, after, tokens):
        return True
    if phrase == "ioc" and {"olympic", "olympics", "paralympic", "paralympics", "games"} & set(tokens):
        return True
    if phrase == "titan" and {"nvidia", "jensen", "huang", "nasa", "saturn", "saturns", "mars"} & set(tokens):
        return True
    if phrase == "titan" and before in {"tech", "kong"}:
        return True
    if phrase == "titan" and after == "biotech":
        return True
    if phrase == "titan" and "huateng" in tokens:
        return True
    if phrase == "itc" and after in {"hotel", "hotels"}:
        return True
    if phrase == "sobha" and after == "singh":
        return True
    if phrase == "emami" and after == "paper":
        return True
    if phrase == "gail" and {"christa", "pike"} & set(tokens):
        return True
    if phrase == "eternal" and (before in {"is", "an"} or after in {"life", "disgrace"}):
        return True
    if phrase == "cyient" and after == "dlm":
        return True
    if phrase == "amber" and "enterprises" not in tokens and "enterprise" not in tokens:
        return True
    if phrase == "sail" and (after == "through" or (before == "sets" and after in {"on", "off", "for", "from", "into"})):
        return True
    # A phone-deal roundup at the retail chain. A store opening still matches.
    if phrase == "reliance" and after == "digital" and {"iphone", "offer", "offers", "discount", "cheaper"} & set(tokens):
        return True
    if phrase == "power grid" and (
        {"america", "americas", "ukraine", "zelenskyy", "zelensky", "england", "englands", "worlds"} & set(tokens)
        or ("emergency" in tokens and "us" in tokens)
    ):
        return True
    if (
        phrase == "icici prudential"
        and after != "life"
        and (
            {"mf", "amc", "amcs", "mutual", "nfo", "fund"} & set(tokens)
            or {"real", "estate"} <= set(tokens)
        )
    ):
        return True
    return False


def _collides(phrase: str, tokens: list[str]) -> bool:
    """True when every occurrence is a different use of the word."""
    parts = phrase.split()
    width = len(parts)
    if width == 0:
        return False
    seen = False
    for index in range(len(tokens) - width + 1):
        if tokens[index:index + width] != parts:
            continue
        seen = True
        before = tokens[index - 1] if index else ""
        after = tokens[index + width] if index + width < len(tokens) else ""
        if not _blocked(phrase, before, after, tokens):
            return False
    return seen


def mentions(title: str, phrases: tuple[str, ...]) -> bool:
    tokens = _TOKEN.findall((title or "").lower())
    hay = f" {' '.join(tokens)} "
    cue = bool(_CUE.search(title or ""))
    for phrase in phrases:
        if f" {phrase} " not in hay or _collides(phrase, tokens):
            continue
        if phrase in _WEAK_PHRASE and not cue:
            continue
        return True
    return False


def is_wrap(title: str) -> bool:
    """A roundup that lists the move. It does not explain it."""
    text = title or ""
    if (
        _WRAP.search(text) or _TOP_LIST.search(text) or _FROM_TO.search(text) or _VS_LIST.search(text)
        or _WEEK_PICK.search(text) or _HISTORY.search(text) or _IPO_GMP.search(text)
    ):
        return True
    # 'Shares slide up to 8% after a block deal' is the reason. 'Stocks fall up to 6%' is a list.
    return bool(_UPTO.search(text) and not _UPTO_KEEPS.search(text))


def _is_aside(title: str) -> bool:
    """A biography or a customer anecdote. An appointment is still the company."""
    text = title or ""
    if _ASIDE.search(text):
        return True
    if _EX_CEO.search(text) and not _APPOINT.search(text):
        return True
    if _CONSUMER_COURT.search(text) and not _CONTEST.search(text):
        return True
    return bool(_WHO.search(text) and not _ROLE.search(text))


def _move_figures(title: str) -> set[str]:
    """Percents that describe the price move, so 19 and 20 are not two events."""
    found = set()
    for match in _MOVE_FIGURE.finditer(title or ""):
        number = match.group(1)
        try:
            value = float(number)
        except ValueError:
            continue
        raw = match.group(0).lower()
        if value <= 100 or any(mark in raw for mark in ("%", "percent", "pc")):
            found.add(number)
    return found


def _one_figure(text: str) -> str:
    """'Rs 8,000' and a slug's 'rs 8 000' are one amount, not 8 and 000."""
    text = re.sub(r"(?<=\d),(?=\d)", "", text)
    previous = None
    while previous != text:
        previous = text
        text = re.sub(r"(?<!\d)(\d{1,2}) (\d{3})(?!\d)", r"\1\2", text)
    return text


def residue(title: str, phrases: tuple[str, ...]) -> Residue:
    """Headline with the company, the paper-noise and the price words removed."""
    move = _move_figures(title or "")
    text = (title or "").lower().replace("₹", " ").replace("%", " ")
    text = _one_figure(text)
    for phrase in sorted(phrases, key=len, reverse=True):
        text = text.replace(phrase, " ")
    numbers = tuple(number for number in _NUMBER.findall(text) if number not in move)
    words = [
        word for word in _TOKEN.findall(text)
        if word not in _ECHO and word not in _STOP and not word.isdigit() and len(word) > 1
    ]
    return Residue(" ".join(words), numbers)


def is_price_echo(title: str, phrases: tuple[str, ...]) -> bool:
    return not residue(title, phrases).text


def _near(one: str, other: str) -> bool:
    """631 crore and 632 crore are one figure. 500 crore and 50 crore are not."""
    if one == other:
        return True
    try:
        left = float(one)
        right = float(other)
    except ValueError:
        return False
    scale = max(abs(left), abs(right), 1.0)
    return abs(left - right) / scale <= 0.01


def _figures_fit(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    """True when the figures can be one event.

    The longer headline may add a figure. A rounding difference counts as the
    same figure. Two amounts of a different size are two events.
    """
    if not left or not right:
        return True
    smaller, larger = sorted((set(left), set(right)), key=len)
    return all(any(_near(one, other) for other in larger) for one in smaller)


def _stems(text: str) -> set[str]:
    found = set()
    for word in text.split():
        if len(word) <= 3:
            continue
        if word.endswith("ship") and len(word) > 7:
            word = word[:-4]
        elif word.endswith("s") and not word.endswith(("us", "ss", "is")) and len(word) > 4:
            word = word[:-1]
        found.add(word)
    return found


def same_story(left: Residue, right: Residue) -> bool:
    """True when two headlines are one event worded twice.

    A different rupee or percent figure is a different event. A crore amount
    off by a rounding is not, and the share's own move (19 percent, 20 percent)
    is not a second event. A long rewrite still matches when it keeps the same
    amount and the same words.
    """
    if not _figures_fit(left.numbers, right.numbers):
        return False
    if not left.text or not right.text:
        return False
    if SequenceMatcher(None, left.text, right.text).ratio() >= 0.42:
        return True
    shared = _stems(left.text) & _stems(right.text)
    smaller = min(len(_stems(left.text)), len(_stems(right.text)))
    # A long rewrite and a short one are the same event when they share a
    # specific word (Airbus, SpaceX, SoftBank), not just 'wins' and 'order'.
    return (
        len(shared) >= 2
        and any(len(word) >= 6 for word in shared)
        and smaller > 0
        and len(shared) / smaller >= 0.5
    )


def _listed(title: str, roster: tuple[tuple[str, ...], ...]) -> bool:
    """A headline that names three watched companies is a list, not a reason."""
    hits = 0
    for phrases in roster:
        if phrases and mentions(title, phrases):
            hits += 1
            if hits >= 3:
                return True
    return False


def stories_for(
    headlines: list[Headline],
    symbol: str,
    name: str,
    since: datetime.datetime,
    already: list[dict],
    room: int,
    roster: tuple[tuple[str, ...], ...] = (),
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
        if _is_aside(item.title) or (roster and _listed(item.title, roster)):
            continue
        if is_price_echo(item.title, phrases):
            continue
        chosen.append(item)
    chosen.sort(key=lambda item: item.published)

    clusters: list[list[tuple[Headline, Residue]]] = []
    for item in chosen:
        mark = residue(item.title, phrases)
        # Compared with every paper already in a cluster. A later wording can
        # match the second paper and miss the first; that is still one story,
        # and it also pulls those two clusters together.
        matched = [
            index
            for index, cluster in enumerate(clusters)
            if any(same_story(mark, prior) for _headline, prior in cluster)
        ]
        if not matched:
            clusters.append([(item, mark)])
            continue
        head = clusters[matched[0]]
        head.append((item, mark))
        for index in reversed(matched[1:]):
            head.extend(clusters[index])
            del clusters[index]

    fresh: list[Story] = []
    for cluster in clusters:
        cluster.sort(key=lambda pair: pair[0].published)
        primary, mark = cluster[0]
        # Any paper in the cluster is enough. A copy stored from an earlier
        # poll has to suppress the whole story, including a wording that only
        # matches that copy.
        if any(_already(item.url, member, already) for item, member in cluster):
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
                copies=tuple(member for _item, member in cluster[1:]),
                copy_urls=tuple(item.url for item, _member in cluster[1:]),
            )
        )
    fresh.sort(key=lambda story: story.published)
    return fresh[:room]


def plan(
    headlines: list[Headline],
    symbol: str,
    name: str,
    since: datetime.datetime,
    already: list[dict],
    cap: int = NEWS_STORY_CAP,
    roster: tuple[tuple[str, ...], ...] = (),
) -> list[NewsAction]:
    """Stories to send for one name. No headline means no message."""
    room = cap - sum(1 for item in already if item.get("symbol") == symbol)
    found = stories_for(headlines, symbol, name, since, already, max(0, room), roster)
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
        urls = item.get("urls") or []
        if url in urls:
            return True
        if any(same_story(mark, prior) for prior in _stored(item)):
            return True
    return False


def _stored(item: dict) -> list[Residue]:
    """The wording that was sent, plus every other paper's wording of it."""
    found = [Residue(str(item.get("words") or ""), tuple(item.get("numbers") or ()))]
    for copy in item.get("copies") or []:
        if isinstance(copy, dict):
            found.append(
                Residue(str(copy.get("words") or ""), tuple(copy.get("numbers") or ()))
            )
    return found


def _record(symbol: str, story: Story) -> dict:
    return {
        "symbol": symbol,
        "url": story.url,
        "title": story.title,
        "words": story.residue.text,
        "numbers": list(story.residue.numbers),
        "copies": [
            {"words": copy.text, "numbers": list(copy.numbers)} for copy in story.copies
        ],
        "urls": list(story.copy_urls),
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
