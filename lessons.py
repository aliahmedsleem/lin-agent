"""Private, explicitly saved corrections and human-readable procedures."""
import json
import re

from continuity import field, folded

KINDS = {"correction", "procedure"}
NORMALIZE = str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ة":"ه","ى":"ي","ـ":None})
STOP = {"شنو","شلون","هسه","اريد","اعرف","شنهي","باچر","اليوم","ممكن","حتى",
        "مرة","على","عندي","بعد","قبل","مشروع","لين","الى","كيف","وشنو","وشلون"}
ASK_PROCEDURE = re.compile(r"^(?:شنو خطوات|ذكريني بخطوات|ذكرني بخطوات|اعرضي مهاره) (.+)$")


def init_lessons(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS learned_lessons (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            kind TEXT NOT NULL CHECK(kind IN ('correction','procedure')),
            title TEXT NOT NULL, title_key TEXT NOT NULL, trigger_phrase TEXT NOT NULL,
            approved_text TEXT NOT NULL, UNIQUE(kind,title_key)
        );
    """)


def simple(text):
    return " ".join(re.findall(r"[^\W_]+", folded(text.translate(NORMALIZE)), flags=re.UNICODE))


def terms(text):
    result = set()
    for word in simple(text).split():
        if len(word) >= 5 and word.startswith("ال"):
            word = word[2:]
        if word in STOP or len(word) < 3:
            continue
        for suffix in ("ها","ك","ي"):
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                word = word[:-len(suffix)]
                break
        if word not in STOP:
            result.add(word)
    return result


def lessons(db):
    keys = ("id","kind","title","trigger","text")
    return [dict(zip(keys,row)) for row in db.execute(
        "SELECT id,kind,title,trigger_phrase,approved_text FROM learned_lessons ORDER BY id DESC"
    )]


def save_lesson(db, data):
    kind = data.get("kind")
    if not isinstance(kind,str) or kind not in KINDS:
        raise ValueError("نوع التعليم لازم يكون تصحيح أو خطوات عمل.")
    title = field(data.get("title"),70)
    title_key = simple(title)
    trigger = field(data.get("trigger",""),180,kind=="procedure")
    text = data.get("text")
    if not title_key:
        raise ValueError("اكتب عنوان واضح.")
    if not isinstance(text,str) or not text.strip() or len(text) > 460 or any(
        not (c.isprintable() or c in "\r\n") for c in text
    ):
        raise ValueError("اكتب النص أو الخطوات، بحد أقصى 460 حرف.")
    with db:
        existing = db.execute("SELECT id FROM learned_lessons WHERE kind=? AND title_key=?",
                              (kind,title_key)).fetchone()
        if not existing and db.execute("SELECT count(*) FROM learned_lessons").fetchone()[0] >= 60:
            raise ValueError("وصلت للحد: 60 تصحيح أو خطوات عمل.")
        db.execute("INSERT INTO learned_lessons(kind,title,title_key,trigger_phrase,approved_text) VALUES (?,?,?,?,?) "
                   "ON CONFLICT(kind,title_key) DO UPDATE SET title=excluded.title,"
                   "trigger_phrase=excluded.trigger_phrase,approved_text=excluded.approved_text",
                   (kind,title,title_key,trigger,text.strip()))


def remove_lesson(db, item):
    if type(item) is not int or item < 1:
        raise ValueError("رقم التعليم غير صالح.")
    with db:
        if db.execute("DELETE FROM learned_lessons WHERE id=?",(item,)).rowcount != 1:
            raise ValueError("ماكو تعليم محفوظ بهذا الرقم.")


def procedure(db, question):
    match = ASK_PROCEDURE.fullmatch(simple(question))
    if not match:
        return None
    row = next((r for r in lessons(db) if r["kind"] == "procedure" and simple(r["title"]) == match[1]),None)
    if row:
        return f'هاي الخطوات اللي حفظتها لمهارة «{row["title"]}»:\n{row["text"]}'
    return None


def example_context(db, question):
    query = simple(question)
    wanted = terms(question)
    if not wanted:
        return ""
    ranked = []
    for row in lessons(db):
        trigger = row["trigger"] or row["title"]
        words = terms(trigger)
        common = len(wanted & words)
        if query == simple(trigger):
            score = 1.1
        elif common >= 2 and common / max(len(words), len(wanted)) >= 0.4:
            score = common / max(len(words), len(wanted))
        else:
            continue
        ranked.append((score,row["id"],row))
    if not ranked:
        return ""
    row = max(ranked, key=lambda item:(item[0],item[1]))[2]
    return json.dumps({key:row[key] for key in ("kind","title","trigger","text")},ensure_ascii=False)
