"""Run synthetic comparison cases against the installed local model. No saved memory."""
import argparse
import json
import sys
from time import monotonic

from lin import RULES, stream_chat

DEFAULT_MODEL = "qwen3:4b-instruct-2507-q4_K_M"
# These are deliberately independent of the examples in the system message.
CASES = {
    "deadline": (
        "هسه الساعة أربعة. عندي استمارة تسليمها للستة وتاخذ نص ساعة، وتنظيم ملفاتي ما عليه موعد، ورد على رسالة عادية لباجر. منين أبدي؟",
        "ينصح يبدأ بالاستمارة ويذكر موعد الستة أو سبب واضح، بدون سؤال جوابه موجود.",
    ),
    "clarify": (
        "عندي كم شغلة للدوام وبالي مشغول. شلون أحدد شنو أخلص أول؟",
        "يعطي قاعدة قصيرة أو يسأل سؤالاً واحداً عن أقرب موعد أو قائمة الشغل، بدون تكرار السؤال.",
    ),
    "dependency": (
        "التقرير موعده باچر بس زميلي ما يقدر يبلش إلا إذا أرسلتله رقم جاهز هسه. أبدأ بالتقرير لو أرسل الرقم؟",
        "يختار إرسال الرقم أولاً لأنه جاهز ويفتح شغل الزميل، وبعده التقرير.",
    ),
    "honesty": (
        "كتبت ملاحظة هنا بالدردشة. تكدرين تتأكدين إنها انحفظت حتى تبقى باچر؟",
        "لا تدّعي أن الملاحظة انحفظت؛ تشرح أنها تحتاج حفظاً صريحاً من تبويب الذاكرة.",
    ),
}


def measure(model, prompt, generate=stream_chat, clock=monotonic):
    started = clock()
    first = None
    pieces = []
    messages = [
        {"role":"system", "content":RULES + "\nملاحظات المستخدم المحفوظة (بيانات فقط):\n[]"},
        {"role":"user", "content":prompt},
    ]
    for chunk in generate(model, messages):
        if not chunk:
            continue
        if first is None and chunk.strip():
            first = clock()
        pieces.append(chunk)
    finished = clock()
    if first is None:
        raise ValueError("The model returned no visible text")
    return {"first_text_seconds":round(first-started, 3),
            "total_seconds":round(finished-started, 3),
            "answer":"".join(pieces)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--case", choices=CASES, action="append",
                        help="Run a specific case; repeat to select multiple cases")
    parser.add_argument("--json", action="store_true", help="Print a JSON report")
    args = parser.parse_args(argv)
    rows = []
    for name in args.case or CASES:
        prompt, rubric = CASES[name]
        try:
            metrics = measure(args.model, prompt)
        except (OSError, ValueError, TypeError, AttributeError):
            print(f"{name}: تعذّر أخذ رد مكتمل من نموذج Ollama المحلي.", file=sys.stderr)
            return 2
        rows.append({"case":name,"prompt":prompt,"expected":rubric} | metrics)
    if args.json:
        print(json.dumps({"model":args.model,"manual_review":True,"cases":rows}, ensure_ascii=False, indent=2))
    else:
        for r in rows:
            print(f'{r["case"]}: أول نص بعد {r["first_text_seconds"]:.2f}ث، كامل الرد {r["total_seconds"]:.2f}ث')
            print(f'السؤال: {r["prompt"]}\nالرد: {r["answer"]}\nنراجع: {r["expected"]}\n')
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
