"""Herkese açık NEU içerikleri; öğrenci hesabı veya oturum bilgisi kullanılmaz."""

from datetime import date, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
import hashlib
import re
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
import xml.etree.ElementTree as ET

from . import __version__
from .notice_rules import normalize_notice, PlainNotice
from .sources import safe_web_url

CALENDAR_URL = "https://neu.edu.tr/akademik/akademik-takvim/"
SOURCES = {
    "announcements": "https://neu.edu.tr/category/duyurular/feed/",
    "news": "https://neu.edu.tr/category/haberler/feed/",
    "dates": CALENDAR_URL,
}
AUDIENCES = ("general", "international", "postgraduate", "prep", "medicine")
MONTHS = "ocak subat mart nisan mayis haziran temmuz agustos eylul ekim kasim aralik".split()


def official_url(value):
    value = safe_web_url(value)
    if not value:
        return ""
    address = urlsplit(value)
    host = address.hostname.lower()
    if address.scheme != "https" or address.port not in (None, 443):
        return ""
    return value if host == "neu.edu.tr" or host.endswith(".neu.edu.tr") else ""


class OfficialRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not official_url(newurl):
            raise ValueError("Unexpected campus redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_public(url):
    if not official_url(url):
        raise ValueError("Invalid campus source")
    request = Request(
        url,
        headers={
            "User-Agent": f"NEUCompanion/{__version__}",
            "Accept": "application/rss+xml, text/html",
        },
    )
    with build_opener(OfficialRedirect()).open(request, timeout=8) as response:
        body = response.read(1_500_001)
    if len(body) > 1_500_000:
        raise ValueError("Campus response too large")
    return body


def plain(value, limit=600):
    parser = PlainNotice()
    parser.feed(str(value or "")[:60000])
    return " ".join("".join(parser.parts).split())[:limit]


def news_category(title):
    text = normalize_notice(title)
    if re.search(r"\b(kolej\w*|lise\w*|ilkokul\w*|ortaogretim)\b", text):
        return "news", False
    if re.search(r"\b(burs\w*|staj\w*|internship\w*|scholarship\w*)\b", text):
        category = "opportunities"
    elif re.search(
        r"\b(otobus\w*|ulasim\w*|kutuphane\w*|servis\w*|bus|transport|library)\b", text
    ):
        category = "services"
    elif re.search(
        r"\b(sinav\w*|kay(?:it|d)\w*|muafiyet\w*|ders ekleme|ders birakma|dersten cekilme|exam\w*|registration)\b",
        text,
    ):
        category = "academic"
    elif re.search(
        r"\b(kurs\w*|turnuva\w*|gezi\w*|etkinlik\w*|seminer\w*|workshop\w*|tournament\w*)\b",
        text,
    ):
        category = "events"
    else:
        category = "news"
    negative = re.search(
        r"iptal edilmedi|iptal edilmeyecek|kapali degil|kapatilmayacak|degismedi|ertelenmedi|not (?:cancelled|closed|changed)|no cancellation",
        text,
    )
    action = re.search(
        r"son (?:gun|basvuru)|deadline|ertelendi|iptal|degisti|degisikli|kapali|kapatil|suspended|closed|rescheduled",
        text,
    )
    return category, bool(
        action and not negative and category in ("academic", "services", "opportunities")
    )


def news_record(row):
    title = plain(row["title"], 260)
    url = official_url(row["url"])
    published = datetime.fromisoformat(row["published_at"].replace("Z", "+00:00"))
    if not title or not url or published.tzinfo is None:
        raise ValueError("Invalid campus item")
    category, important = news_category(title)
    result = {
        "id": hashlib.sha256(url.encode()).hexdigest()[:24],
        "title": title,
        "url": url,
        "published_at": published.isoformat(),
        "summary": plain(row.get("summary", ""), 350),
        "category": category,
        "important": important,
        "audience": row.get("audience", audience_for(title)),
    }
    if result["audience"] not in AUDIENCES:
        raise ValueError("Invalid campus audience")
    if row.get("deadline"):
        result["deadline"] = date.fromisoformat(row["deadline"]).isoformat()
    return result


def parse_rss(body):
    if b"<!DOCTYPE" in body.upper() or b"<!ENTITY" in body.upper():
        raise ValueError("Unsupported RSS document")
    root = ET.fromstring(body)
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise ValueError("Expected RSS feed")
    rows = []
    for item in channel.findall("item")[:100]:
        try:
            rows.append(
                news_record(
                    {
                        "title": item.findtext("title"),
                        "url": item.findtext("link"),
                        "published_at": parsedate_to_datetime(
                            item.findtext("pubDate")
                        ).isoformat(),
                        "summary": item.findtext("description"),
                    }
                )
            )
        except (ValueError, TypeError, KeyError, AttributeError):
            continue
    if channel.findall("item") and not rows:
        raise ValueError("No valid campus items")
    return rows


def audience_for(title):
    text = normalize_notice(title)
    for term, group in (
        ("tip fakultesi", "medicine"),
        ("hazirlik", "prep"),
        ("uluslararasi ogrenci", "international"),
        ("lisansustu", "postgraduate"),
    ):
        if term in text:
            return group
    return "general"


def date_record(row):
    start = date.fromisoformat(row["start"])
    end = date.fromisoformat(row.get("end", row["start"]))
    title = plain(row["title"], 220)
    url = official_url(row.get("url", CALENDAR_URL))
    if not title or not url or end < start or (end - start).days > 120:
        raise ValueError("Invalid campus date")
    audience = row.get("audience", audience_for(title))
    if audience not in AUDIENCES:
        raise ValueError("Invalid campus audience")
    text = normalize_notice(title)
    kind = "deadline" if "son gun" in text or "deadline" in text else "period"
    identity = f"{start}|{end}|{title}"
    return {
        "id": hashlib.sha256(identity.encode()).hexdigest()[:24],
        "start": str(start),
        "end": str(end),
        "title": title,
        "url": url,
        "audience": audience,
        "kind": kind,
    }


def parse_date_range(value):
    tokens = re.findall(r"\d{4}|\d{1,2}|[a-z]+", normalize_notice(value).split(";")[0])
    years = [int(t) for t in tokens if t.isdigit() and len(t) == 4]
    months = [MONTHS.index(t) + 1 for t in tokens if t in MONTHS]
    days = [int(t) for t in tokens if t.isdigit() and len(t) < 4]
    if len(years) != 1 or not months or not days or len(months) > 2 or len(days) > 2:
        raise ValueError("Invalid Turkish calendar date")
    year = years[0]
    start_year = year
    if months[0] > months[-1]:
        start_year -= 1
    start = date(start_year, months[0], days[0])
    end = date(year, months[-1], days[-1])
    return str(start), str(end)


class CalendarTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows, self.cells, self.parts = [], [], []
        self.in_cell = False

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.cells = []
        if tag in ("td", "th"):
            self.parts, self.in_cell = [], True

    def handle_data(self, data):
        if self.in_cell:
            self.parts.append(data)

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.in_cell:
            self.cells.append(" ".join(self.parts))
            self.in_cell = False
        if tag == "tr" and len(self.cells) == 2:
            self.rows.append(self.cells)


def parse_calendar(body):
    parser = CalendarTable()
    parser.feed(body.decode("utf-8-sig"))
    rows = []
    for value, title in parser.rows:
        text = normalize_notice(title)
        if not re.search(r"ders|sinav|tatil|kayit|mezuniyet|diploma", text):
            continue
        if re.search(
            r"akademik personele|etkinlestirilmesi|sisteme girisi|not teslim|harc|odeme|program calismalari",
            text,
        ):
            continue
        try:
            start, end = parse_date_range(value)
            rows.append(date_record({"start": start, "end": end, "title": title}))
        except ValueError:
            continue
    if not rows:
        raise ValueError("Calendar table not found")
    return rows
