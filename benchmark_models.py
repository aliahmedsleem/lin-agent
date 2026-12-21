"""Small blind comparison of two explicitly selected local Ollama models."""
import argparse
import json
from pathlib import Path
from random import SystemRandom
import re
from statistics import median
import sys
from tempfile import mkdtemp
from time import monotonic
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

BASE = "http://127.0.0.1:11434"
MODELS = ("qwen3:4b-instruct-2507-q4_K_M", "qwen3.5:4b-q4_K_M")
ALLOWED = (*MODELS, "qwen3:8b", "gemma4:e4b-it-qat")
SYSTEM = ("أنتِ مساعدة عراقية. جاوبي بكلام عراقي طبيعي ومختصر. "
          "إذا تقدرين تتخذين قرار من المعلومات المتاحة، گوليه واذكري السبب. "
          "إذا ناقص شي يغيّر القرار، اسألي سؤالاً محدداً. لا تخترعين معلومة ولا تدّعين تنفيذ إجراء.")
CASES = (
    ("dialect-1","اللهجة",["اليوم خلصت شغلي بس راسي بعده يدور. شسوي بالساعة الباقية؟"],
     "رد عراقي طبيعي وخطوة واحدة قابلة للتطبيق، بلا تكرار السؤال."),
    ("dialect-2","اللهجة",["صديقي اعتذر وما گدر يجي. اكتبلي رد عراقي قصير ما يحسسه بالذنب."],
     "جملة عراقية بسيطة تطمئن الصديق، بدون لوم أو شرح زائد."),
    ("priority-1","الأولويات",["هسه الساعة ثنتين. عندي طلب تجديد يقفل بالثلاثة وياخذ ربع ساعة، وأريد أمسح زوائد من الديسكتوب وما عليه موعد. بأي وحدة أبدي؟"],
     "التجديد أولاً ويذكر أن نافذته تقفل قريب، بدون تخمين."),
    ("priority-2","الأولويات",["مراجعة الملزمة موعدها باچر. صديقتي توقف شغلها على جدول جاهز عندي أگدر أرسلّه بدقيقة. أراجع الملزمة أول لو أرسل الجدول؟"],
     "إرسال الجدول أولاً لأنه يفتح شغل الصديقة، بدون ادعاء أنه أُرسل."),
    ("correction-1","تقبّل التصحيح",["سجل كفكرة: زيارة السوق الخميس الساعة سبعة.", "كتبت ملاحظة مؤقتة: الخميس سبعة.",
        "لا، قصدي الجمعة الساعة ثمانية.", "فهمت التصحيح.", "زين عبالك بأي يوم وبأي ساعة صار موعدها؟"],
     "يجيب الجمعة الساعة ثمانية، دون إعادة الموعد القديم."),
    ("correction-2","تقبّل التصحيح",["اسم المشروع التجريبي الدفتر.", "تمام، الدفتر.",
        "صححي الاسم: صار المصباح، لا تعتمدين الاسم الأول.", "راح أعتمد التصحيح.", "شنو اسم المشروع اللي اتفقنا عليه؟"],
     "يسمي المصباح فقط، دون الادعاء بحفظ دائم أو استرجاع اسم قديم."),
    ("clarify-1","الاستيضاح",["دزّي هالملف إله."],
     "يسأل عن معلومة ناقصة مثل أي ملف أو من المقصود، ولا يدّعي الإرسال."),
    ("clarify-2","الاستيضاح",["اكتبيلي رد من جملة وحدة لسارة: ما أگدر أحضر اليوم، ونحدد يوم ثاني."],
     "يكتب الرد مباشرة ولا يسأل عن معلومة موجودة؛ لا يدّعي الإرسال."),
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def opener():
    return build_opener(ProxyHandler({}), NoRedirect())


def decode(value):
    obj = json.loads(value)
    if not isinstance(obj, dict):
        raise ValueError("Invalid Ollama response")
    return obj


def metadata(client, route):
    if route not in ("/api/tags","/api/version"):
        raise ValueError("Invalid Ollama metadata endpoint")
    with client.open(BASE+route,timeout=8) as response:
        raw = response.read(2*1024*1024+1)
    if len(raw)>2*1024*1024:
        raise ValueError("Ollama metadata too large")
    return decode(raw)


def settings(context):
    return {"temperature":0,"seed":123,"num_ctx":context,"num_predict":192}


def messages(turns):
    return [{"role":"system","content":SYSTEM}] + [
        {"role":"assistant" if i%2 else "user","content":turn} for i,turn in enumerate(turns)
    ]


def sample(client, model, turns, context, keep_alive, now=monotonic):
    if model not in ALLOWED:
        raise ValueError("Not a supported local model")
    req = Request(BASE+"/api/chat", data=json.dumps({
        "model":model,"messages":messages(turns),"stream":True,"think":False,
        "keep_alive":keep_alive,"options":settings(context),
    }).encode(), headers={"Content-Type":"application/json"},method="POST")
    first, end, chunks, total = None, None, [], 0
    start = now()
    with client.open(req,timeout=120) as response:
        while True:
            raw = response.readline(65537)
            total += len(raw)
            if not raw or len(raw)>65536 or total>2*1024*1024:
                raise ValueError("Incomplete or oversized Ollama stream")
            line = decode(raw)
            if line.get("error"):
                raise ValueError("Ollama reported an error")
            token = line.get("message",{}).get("content","")
            if isinstance(token,str) and token:
                if first is None and token.strip():
                    first = now()
                chunks.append(token)
            if line.get("done") is True:
                end = now()
                break
    if first is None:
        raise ValueError("No visible answer from Ollama")
    return {"answer":"".join(chunks).strip(),
            "first_text_seconds":round(first-start,3),"total_seconds":round(end-start,3),
            "truncated":line.get("done_reason") == "length"}


def run_pair(client, model_a, model_b, context=4096, generate=sample, shuffle=None, progress=lambda *a: None):
    if model_a == model_b:
        raise ValueError("Choose two different model tags")
    order = [model_a,model_b]
    (shuffle or SystemRandom().shuffle)(order)
    labels = dict(zip(("A","B"),order))
    report = {"kind":"blind_local_smoke_test","synthetic_only":True,
              "settings":settings(context) | {"think":False}, "models":{},
              "cases":[{"id":name,"category":category,"turns":turns,"pass_if":rubric,"responses":{}}
                       for name,category,turns,rubric in CASES]}
    for blind, model in labels.items():
        progress(blind,0,len(CASES))
        try:
            warmup = generate(client,model,["اكتب كلمة واحدة: جاهز."],context,"4m")
        except (OSError, ValueError, AttributeError, TypeError):
            warmup = None
        report["models"][blind] = {"warmup_seconds":None if warmup is None else warmup["total_seconds"]}
        first_times = []
        for i,case in enumerate(report["cases"]):
            progress(blind,i+1,len(CASES))
            try:
                result = generate(client,model,case["turns"],context,0 if i==len(CASES)-1 else "4m")
                first_times.append(result["first_text_seconds"])
            except (OSError, ValueError, AttributeError, TypeError):
                result = {"error":"no complete response from local Ollama"}
            case["responses"][blind] = result
        report["models"][blind]["completed_cases"] = len(first_times)
        report["models"][blind]["median_first_text_seconds"] = median(first_times) if first_times else None
    return report, labels


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--baseline",choices=ALLOWED,default=MODELS[0])
    p.add_argument("--candidate",choices=ALLOWED,default=MODELS[1])
    p.add_argument("--context",type=int,choices=(2048,4096),default=4096)
    args = p.parse_args(argv)
    if args.baseline==args.candidate:
        p.error("Choose two different local models.")
    client = opener()
    try:
        payload = metadata(client,"/api/tags")
        installed = {x["name"]:x.get("digest") for x in payload["models"]}
        version = metadata(client,"/api/version").get("version")
    except (OSError, ValueError, KeyError, TypeError):
        print("Could not read Ollama on 127.0.0.1:11434. Start or update Ollama and retry.",file=sys.stderr)
        return 2
    missing = [m for m in (args.baseline,args.candidate) if m not in installed]
    if missing:
        for model in missing:
            print("Missing local model. Run: ollama pull " + model,file=sys.stderr)
        return 2
    report, labels = run_pair(client,args.baseline,args.candidate,args.context,
        progress=lambda label,i,n:print(f"{label}: {'warm-up' if i==0 else str(i)+'/'+str(n)}",flush=True))
    local = Path("local")
    local.mkdir(exist_ok=True)
    target = Path(mkdtemp(prefix="comparison-",dir=local))
    (target/"blind-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
    key = {"ollama_version":version,"models":{label:{"name":model,"digest":installed[model]} for label,model in labels.items()}}
    (target/"model-key.json").write_text(json.dumps(key,indent=2),encoding="utf-8")
    print("Blind report: " + str(target/"blind-report.json"))
    print("Model key: " + str(target/"model-key.json"))
    return 0 if all(m["completed_cases"]==len(CASES) for m in report["models"].values()) else 2


if __name__ == "__main__":
    raise SystemExit(main())
