"""Bounded public documentation reader. Web content is never an instruction."""
import hashlib
from html.parser import HTMLParser
import re
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

SOURCES = {
    "python-venv": {
        "url": "https://docs.python.org/3.12/library/venv.html",
        "label": "Python: virtual environments",
        "keywords": ("venv", "virtual environment", "بيئة افتراضية", "بيئة بايثون"),
    },
    "ollama-context": {
        "url": "https://docs.ollama.com/context-length",
        "label": "Ollama: context length",
        "keywords": ("ollama", "context length", "سياق النموذج", "طول السياق"),
    },
    "ollama-linux": {
        "url": "https://docs.ollama.com/linux",
        "label": "Ollama: Linux",
        "keywords": ("ollama على", "ollama linux", "تثبيت ollama", "اولاما على"),
    },
}
MAX_BYTES = 768 * 1024
NOISY = {"script", "style", "noscript", "svg", "nav", "footer", "template", "form", "button", "pre"}
BODY = {"h1", "h2", "h3", "p"}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class Excerpts(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.skip = []
        self.lines = []
        self.active = None
        self.fragments = []

    def handle_starttag(self, tag, attrs):
        if tag in NOISY:
            self.skip.append(tag)
        if not self.skip and tag in BODY:
            self.active = tag
            self.fragments = []

    def handle_endtag(self, tag):
        if self.skip:
            if tag == self.skip[-1]:
                self.skip.pop()
            return
        if tag == self.active:
            text = re.sub(r"\s+", " ", "".join(self.fragments)).strip()
            text = "".join(c for c in text if c.isprintable())
            if len(text) >= 12 and len(self.lines) < 32:
                self.lines.append(text[:320])
            self.active = None

    def handle_data(self, text):
        if self.active and not self.skip:
            self.fragments.append(text)


def fetch_excerpt(source):
    if source not in SOURCES:
        raise ValueError("المصدر غير موجود بالقائمة المحددة.")
    url = SOURCES[source]["url"]
    request = Request(url, headers={"Accept":"text/html","User-Agent":"LinAgentDocs/0.1"},
                      method="GET")
    # Do not inherit HTTP proxies, cookies, credentials, user URLs, or redirects.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(request, timeout=10) as response:
        if response.headers.get_content_type() != "text/html":
            raise ValueError("المصدر ما رجّع صفحة HTML.")
        raw = response.read(MAX_BYTES + 1)
        encoding = response.headers.get_content_charset() or "utf-8"
    if len(raw) > MAX_BYTES:
        raise ValueError("صفحة المصدر أكبر من حد المعاينة.")
    parser = Excerpts()
    parser.feed(raw.decode(encoding, errors="replace"))
    parser.close()
    if not parser.lines:
        raise ValueError("ما حصلت نصاً صالحاً للمعاينة.")
    return "\n".join(parser.lines)[:3800]


def ensure_knowledge(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS pending_study (
          source TEXT PRIMARY KEY, revision TEXT NOT NULL, excerpt TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS approved_study (
          source TEXT PRIMARY KEY, revision TEXT NOT NULL, note TEXT NOT NULL
        );
    """)


def preview(db, source):
    excerpt = fetch_excerpt(source)
    revision = hashlib.sha256(excerpt.encode()).hexdigest()[:16]
    with db:
        db.execute(
            "INSERT INTO pending_study VALUES (?,?,?) ON CONFLICT(source) DO UPDATE "
            "SET revision=excluded.revision, excerpt=excluded.excerpt",
            (source, revision, excerpt))
    return revision, excerpt


def approved(db):
    return db.execute("SELECT source,revision,note FROM approved_study ORDER BY source").fetchall()


def approve(db, source, revision, note):
    note = note.strip()
    if source not in SOURCES or not 12 <= len(note) <= 420 or not note.isprintable():
        raise ValueError("اكتب خلاصة واضحة من 12 إلى 420 حرفاً بدون أسطر أو رموز تحكم.")
    with db:
        cur = db.execute(
            "INSERT INTO approved_study SELECT source,revision,? FROM pending_study "
            "WHERE source=? AND revision=? ON CONFLICT(source) DO UPDATE "
            "SET revision=excluded.revision, note=excluded.note", (note, source, revision))
        if cur.rowcount != 1:
            raise ValueError("رمز المعاينة ما يطابق آخر نسخة. راجعها من جديد.")
    return note


def context_for(db, question):
    text = question.casefold()
    ranked = []
    for source, _, note in approved(db):
        item = SOURCES.get(source)
        if not item:
            continue
        score = sum(len(key) for key in item["keywords"] if re.search(
            r"(?<![\w])" + re.escape(key) + r"(?![\w])", text))
        if score:
            ranked.append((score, item["url"], note))
    ranked.sort(reverse=True)
    return [{"source":url,"note":note} for _, url, note in ranked[:1]]
