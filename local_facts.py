"""Exact, read-only answers for clock and current application capabilities."""
from datetime import datetime
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from continuity import folded

AR = str.maketrans({"أ":"ا","إ":"ا","آ":"ا","ة":"ه","ى":"ي","ـ":None})
CLOCK = re.compile(
    r"^(?:كم (?:الوقت|الساعه)(?: (?:حاليا|الان|هسه))?"
    r"|(?:شكد|شگد) (?:الوقت|الساعه)(?: (?:حاليا|الان|هسه))?"
    r"|(?:الوقت|الساعه)(?: (?:حاليا|الان|هسه))? (?:شكد|شگد|كم))"
    r"(?: (?P<place>.+))?$"
)
CAPABILITY = re.compile(
    r"^(?:هل )?(?:(?:تكدرين|تگدرين|تقدرين|تستطيعين) |ممكن )?"
    r"(?:تحدثين|تحديث|تحدثي|تعدلين|تطورين) (?:نفسك|نفسج|الكود|كودك|كودج)$"
)


def baghdad_time(now=None):
    try:
        zone = ZoneInfo("Asia/Baghdad")
        current = datetime.now(zone) if now is None else now.astimezone(zone)
    except (ZoneInfoNotFoundError, OSError):
        return "ما گدرت أقرا توقيت بغداد من السيرفر، فما راح أخمّن."
    hour = current.hour % 12 or 12
    period = "صباحاً" if current.hour < 12 else "مساءً"
    return f"حسب ساعة السيرفر، هسه ببغداد {hour}:{current.minute:02d} {period}."


def local_fact(question, now=None):
    text = folded(question.translate(AR)).strip(" ؟?!.,،")
    text = re.sub(r"^(?:زين )?(?:لين )","",text)
    if CAPABILITY.fullmatch(text):
        return ("لا، ما أعدّل كودي ولا أثبّت تحديثات من نفسي. "
                "أگدر أستخدم المعرفة اللي تراجعها وتعتمدها، وتحديث البرنامج تسويه إنت من السيرفر.")
    text = re.sub(r"^(?:هل )?(?:تعرفين|تدرين|تكدرين تكولين|تگدرين تگولين|تعرف) ","",text)
    result = CLOCK.fullmatch(text)
    if not result:
        return None
    place = result["place"]
    if place and place not in {"بغداد","ببغداد","في بغداد","بتوقيت بغداد"}:
        return "هالنسخة تقرأ توقيت بغداد بس. ما راح أخمّن توقيت مكان ثاني."
    return baghdad_time(now)
