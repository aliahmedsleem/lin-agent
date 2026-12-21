"""Owner-written profile and checkpoints, independent of model quality."""
from datetime import datetime, timezone
import json
import re
import unicodedata

TONES = {"warm":"عراقي دافي ومختصر", "direct":"عراقي مباشر ومختصر"}
SPACE = re.compile(r"\s+")
RECALL = re.compile(r"^(وين وقفنا|وين وصلنا|شنو الخطوة الجاية|منين نكمل)(?:\s+(.+))?$")


def init_continuity(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS personal_profile (
            id INTEGER PRIMARY KEY CHECK(id=1), address TEXT NOT NULL,
            tone TEXT NOT NULL, preferences TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS checkpoints (
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
            title_key TEXT UNIQUE NOT NULL, decision TEXT NOT NULL,
            next_step TEXT NOT NULL, updated_at TEXT NOT NULL
        );
    """)


def field(value, limit, optional=False):
    if not isinstance(value, str):
        raise ValueError("صيغة الحقل غير صحيحة.")
    value = SPACE.sub(" ", value.strip())
    if len(value) > limit or (not optional and not value) or not all(c.isprintable() for c in value):
        raise ValueError(f"راجع الحقل؛ الحد {limit} حرفاً.")
    return value


def folded(value):
    value = unicodedata.normalize("NFKC",value).casefold()
    value = "".join(c for c in value if not unicodedata.combining(c))
    return SPACE.sub(" ", value.strip())


def profile(db):
    row = db.execute("SELECT address,tone,preferences FROM personal_profile WHERE id=1").fetchone()
    return dict(zip(("address","tone","preferences"),row)) if row else {
        "address":"", "tone":"warm", "preferences":""
    }


def save_profile(db, data):
    address = field(data.get("address",""),50,True)
    preferences = field(data.get("preferences",""),280,True)
    tone = data.get("tone")
    if not isinstance(tone, str) or tone not in TONES:
        raise ValueError("اختار أسلوباً موجوداً بالقائمة.")
    with db:
        db.execute("INSERT INTO personal_profile VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE "
                   "SET address=excluded.address,tone=excluded.tone,preferences=excluded.preferences",
                   (address,tone,preferences))


def checkpoints(db):
    columns = ("id","title","decision","next_step","updated_at")
    return [dict(zip(columns,row)) for row in db.execute(
        "SELECT id,title,decision,next_step,updated_at FROM checkpoints ORDER BY updated_at DESC,id DESC"
    )]


def save_point(db, data):
    title = field(data.get("title"),75)
    decision = field(data.get("decision"),320)
    step = field(data.get("next_step"),320)
    stamp = datetime.now(timezone.utc).isoformat()
    with db:
        key = folded(title)
        existing = db.execute("SELECT id FROM checkpoints WHERE title_key=?",(key,)).fetchone()
        if not existing and db.execute("SELECT count(*) FROM checkpoints").fetchone()[0] >= 50:
            raise ValueError("وصلت للحد: 50 مشروع.")
        db.execute("INSERT INTO checkpoints(title,title_key,decision,next_step,updated_at) VALUES (?,?,?,?,?) "
                   "ON CONFLICT(title_key) DO UPDATE SET title=excluded.title,decision=excluded.decision,"
                   "next_step=excluded.next_step,updated_at=excluded.updated_at",
                   (title,key,decision,step,stamp))


def remove_point(db, item):
    if type(item) is not int or item < 1:
        raise ValueError("رقم نقطة المتابعة مو صحيح.")
    with db:
        if db.execute("DELETE FROM checkpoints WHERE id=?",(item,)).rowcount != 1:
            raise ValueError("ماكو نقطة بهذا الرقم.")


def recall(db, question):
    clean = folded(question).rstrip("؟?! .،")
    match = RECALL.fullmatch(clean)
    if not match:
        return None
    rows = checkpoints(db)
    suffix = match.group(2)
    if suffix:
        suffix = re.sub(r"^(?:بمشروع\s+|بـ\s*|بخصوص\s+|ب\s+)","",suffix)
        chosen = [row for row in rows if folded(row["title"]) == suffix]
        if not chosen:
            return "ما لقيت نقطة متابعة محفوظة لهذا المشروع. اختار اسمه مثل ما هو بتبويب «شخصية ومتابعة»."
    elif not rows:
        return "بعد ماكو نقطة متابعة محفوظة. احفظ آخر قرار والخطوة الجاية بتبويب «شخصية ومتابعة»."
    elif len(rows) > 1:
        return "تقصد أي مشروع؟ " + "، ".join(row["title"] for row in rows[:6]) + "؟"
    else:
        chosen = rows
    row = chosen[0]
    return f'حسب آخر نقطة حفظتها بمشروع «{row["title"]}»:\nآخر قرار: {row["decision"]}\nالخطوة الجاية: {row["next_step"]}'


def profile_context(db, question):
    p = profile(db)
    output = {}
    if p["address"] or p["preferences"] or p["tone"] != "warm":
        output["الأسلوب"] = TONES[p["tone"]]
        if p["address"]:
            output["اسم المستخدم الصريح"] = p["address"]
        if p["preferences"]:
            output["تفضيلات"] = p["preferences"]
    match = [r for r in checkpoints(db) if re.search(
        r"(?<!\w)" + re.escape(folded(r["title"])) + r"(?!\w)", folded(question))]
    if len(match) == 1:
        output["نقطة متابعة صريحة"] = {
            key: match[0][key][:240] for key in ("title","decision","next_step")
        }
    return json.dumps(output, ensure_ascii=False) if output else ""
