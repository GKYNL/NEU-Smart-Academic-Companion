"""Duyurulardaki ders değişikliği ifadeleri. Kaynak kayıtları değiştirilmez."""

from html.parser import HTMLParser
import re
import unicodedata


class PlainNotice(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "blockquote", "code", "pre"):
            self.hidden += 1
        if tag in ("p", "div", "br", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style", "blockquote", "code", "pre"):
            self.hidden = max(0, self.hidden - 1)
        if tag in ("p", "div", "li", "h1", "h2", "h3"):
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def normalize_notice(text):
    """HTML ve harf farklarını kaldırır; aynı metin aynı sonucu verir."""
    parser = PlainNotice()
    parser.feed(str(text or "")[:60000])
    plain = "".join(parser.parts).casefold().replace("ı", "i").replace("’", "'")
    plain = "".join(
        char
        for char in unicodedata.normalize("NFKD", plain)
        if not unicodedata.combining(char)
    )
    plain = re.sub(r"[^\S\n]+", " ", plain)
    return re.sub(r"\n\s*\n+", "\n", plain).strip()


SUBJECTS = {
    "exam": r"\b(?:sinav\w*|vize\w*|final|exam\w*|quiz\w*|midterm\w*)\b",
    "assignment": r"\b(?:odev\w*|proje\w*|teslim\w*|assignment\w*|submission\w*|deadline\w*|homework)\b",
    "class": r"\b(?:ders\w*|lecture\w*|class(?:es)?|lesson\w*|session\w*|lab|laboratory)\b",
}

SIGNALS = {
    "cancelled": (
        r"\b(?:cancelled|canceled|iptal(?:dir|i)?)\b|"
        r"\b(?:class|lecture|lesson|session) cancellation\b|"
        r"\b(?:no (?:class(?:es)?|lectures?|lessons?|sessions?)|"
        r"(?:ders\w*|sinav\w*) (?:yok|yapilmayacak\w*|olmayacak\w*)|"
        r"(?:class|lecture|exam|lesson|session) (?:is off|will not be held|won't be held))\b"
    ),
    "rescheduled": (
        r"\b(?:rescheduled|reschedule|rescheduling|rescedhuled|resceduled|resheduled|"
        r"postponed|postponement|ertelendi|ertelenmistir|ertelenecek\w*|ertelenebilir\w*)\b|"
        r"\b(?:ders\w*|sinav\w*|tarih\w*|saat\w*) (?:degisti|degistirildi|degisecek)\b"
    ),
    "delayed": (
        r"\b(?:gecikecegim|gecikecegiz|gecikebilirim|gecikiyorum|gec baslayacak\w*|"
        r"gec baslayabilir\w*|"
        r"gec (?:gelecegim|kalacagim)|running late|"
        r"(?:i am|i'm|i will be|i'll be|we will be|we'll be) (?:a little |slightly )?late|"
        r"(?:i|we) will (?:come|arrive) late|"
        r"(?:start|starts|starting|begin|begins) (?:a little |slightly )?late)\b|"
        r"\b(?:class|lecture|lesson|session|exam) (?:is |will be )?(?:delayed|late)\b"
    ),
    "unavailable": (
        r"\b(?:gelemeyecegim|gelemeyecegiz|katilamayacagim|katilamayacagiz|"
        r"ders yapamayacagim|(?:i |we )(?:cannot|can't|can not) (?:come|attend)|"
        r"(?:i |we )(?:will not|won't) be able to (?:come|attend)|"
        r"(?:i am|i'm|we are|we're) unable to (?:come|attend))\b"
    ),
}

IRRELEVANT = re.compile(
    r"\b(?:subscription|membership|account|payment|reservation|order|"
    r"abonelik\w*|uyelik\w*|hesabiniz|odeme\w*|rezervasyon\w*|siparis\w*)\b|"
    r"\b(?:cancellation policy|late submissions?|late assignments?|late homework|"
    r"gec teslim\w*|gec gelen odev\w*)\b"
)
CONDITIONAL = re.compile(
    r"\b(?:if|unless|in case|eger|sayet|olursa|edilirse|iptalinde|"
    r"olmasi halinde|edilmesi halinde|olmasi durumunda|edilmesi durumunda|ihtimaline karsi)\b"
)
UNCERTAIN = re.compile(
    r"\b(?:may|might|could|possibly|perhaps|olabilir|ertelenebilir\w*|"
    r"baslayabilir\w*|gecikebilirim|muhtemel\w*)\b"
)


def _subject(clause, position, fallback):
    candidates = []
    for subject, pattern in SUBJECTS.items():
        for match in re.finditer(pattern, clause):
            candidates.append((abs(match.start() - position), subject))
    return min(candidates)[1] if candidates else fallback


def _negated(clause, match, kind):
    before = clause[max(0, match.start() - 55) : match.start()].rsplit(",", 1)[-1]
    after = clause[match.end() : match.end() + 55]
    if kind == "unavailable":
        return bool(re.search(r"\b(?:not true|incorrect|yanlis)\b", before))
    return bool(
        re.search(r"\b(?:not|never|won't)(?:\W+\w+){0,4}\W*$|\bno(?: longer)?\W*$", before)
        or re.match(
            r"\s+(?:degil\w*|edilme(?:di|mis|yecek)\w*|etme(?:di|mis|yecek)\w*|"
            r"olmadi|olmayacak\w*|olmayip|yok)\b",
            after,
        )
    )


def classify_notice(text, default_subject="general"):
    """kind/subject/matched sinyali veya None; bir iptal kararı üretmez.

    kind: cancelled, rescheduled, delayed, unavailable, possible.
    subject: class, exam, assignment, general.
    matched: normalize edilmiş kısa eşleşme, arayüzde kaynak metnin yerini almaz.
    """
    plain = normalize_notice(text)
    if not plain:
        return None
    found_subjects = [name for name, pattern in SUBJECTS.items() if re.search(pattern, plain)]
    fallback = found_subjects[0] if len(found_subjects) == 1 else default_subject
    if fallback not in (*SUBJECTS, "general"):
        fallback = "general"
    clauses = re.split(r"[\n;.!]+|\b(?:ama|ancak|fakat|but|however)\b", plain)
    candidates, negatives = [], set()
    for clause in clauses:
        if IRRELEVANT.search(clause) or CONDITIONAL.search(clause):
            continue
        for kind, pattern in SIGNALS.items():
            for match in re.finditer(pattern, clause):
                subject = _subject(clause, match.start(), fallback)
                if subject == "general" and kind not in ("unavailable", "delayed"):
                    continue
                if kind == "delayed" and subject == "assignment":
                    continue
                if _negated(clause, match, kind):
                    negatives.add((kind, subject))
                    continue
                # Soru, gerçekleşmiş bir değişiklik bildirimi değildir.
                if "?" in clause or re.search(r"\b(?:mi|midir)\b", clause):
                    continue
                category = "possible" if UNCERTAIN.search(clause) else kind
                candidates.append(
                    (
                        kind,
                        subject,
                        {"kind": category, "subject": subject, "matched": match.group()},
                    )
                )
    for kind in SIGNALS:
        for actual, subject, result in candidates:
            if actual == kind and (kind, subject) not in negatives:
                return result
    return None
