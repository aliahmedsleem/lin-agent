"""Private loopback workspace for Lin. No external services or privileged actions."""
import argparse
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
from threading import BoundedSemaphore

from lin import command, connect, notes, stream_chat, system_message
from continuity import checkpoints, profile, recall, remove_point, save_point, save_profile
from local_facts import local_fact
from lessons import example_context, lessons, procedure, remove_lesson, save_lesson

STATIC = {"web/index.html":"text/html; charset=utf-8","web/app.css":"text/css; charset=utf-8",
          "web/app.js":"text/javascript; charset=utf-8"}
BASE = Path(__file__).resolve().parent
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
       "base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
MAX_REQUEST = 12 * 1024


class Workspace(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, db, model, demo, token):
        super().__init__(("127.0.0.1", port), Handler)
        self.host = f"127.0.0.1:{self.server_port}"
        self.origin = "http://" + self.host
        self.db, self.model, self.demo, self.token = db, model, demo, token
        self.chat_slot = BoundedSemaphore(1)

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(15)
        return connection, address


class Handler(BaseHTTPRequestHandler):
    server_version = "LinWorkspace"
    sys_version = ""

    def log_message(self, *_):
        pass

    def headers_for(self, status, mime, length=None):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if length is not None:
            self.send_header("Content-Length", str(length))
        self.end_headers()

    def json_out(self, status, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.headers_for(status, "application/json; charset=utf-8", len(body))
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get("Host") != self.server.host:
            self.json_out(403, {"error":"عنوان غير معتمد."})
            return
        path = {"/":"web/index.html","/app.css":"web/app.css","/app.js":"web/app.js"}.get(self.path)
        if not path:
            self.json_out(404, {"error":"المسار غير موجود."})
            return
        body = (BASE / path).read_bytes()
        self.headers_for(200, STATIC[path], len(body))
        self.wfile.write(body)

    def read_body(self):
        size = self.headers.get("Content-Length", "")
        if len(size) > 6 or not size.isascii() or not size.isdecimal() or not 0 < int(size) <= MAX_REQUEST:
            raise ValueError()
        body = json.loads(self.rfile.read(int(size)))
        if not isinstance(body, dict):
            raise ValueError()
        return body

    def do_POST(self):
        if (self.headers.get("Host") != self.server.host or self.headers.get("Origin") != self.server.origin
                or self.headers.get_content_type() != "application/json"):
            self.json_out(403, {"error":"الطلب غير معتمد."})
            return
        auth = self.headers.get("Authorization", "")
        if not auth.isascii() or not secrets.compare_digest(auth, "Bearer " + self.server.token):
            self.json_out(401, {"error":"مفتاح الجلسة غير صحيح."})
            return
        try:
            req = self.read_body()
        except (ValueError, TimeoutError):
            self.json_out(400, {"error":"الطلب غير صالح."})
            return
        if self.path == "/api/chat":
            self.chat(req)
        elif self.path in {"/api/state","/api/action","/api/continuity","/api/lesson"}:
            with closing(connect(self.server.db)) as db:
                if self.path == "/api/state":
                    self.json_out(200, {"demo":self.server.demo, "notes":notes(db),
                        "skills":db.execute("SELECT name,action FROM skills ORDER BY name").fetchall(),
                        "profile":profile(db),"points":checkpoints(db),"lessons":lessons(db)})
                elif self.path == "/api/lesson":
                    try:
                        if req.get("action") == "save":
                            save_lesson(db,req)
                            message = "انحفظ بذاكرة التعلّم المحلية."
                        elif req.get("action") == "remove":
                            remove_lesson(db,req.get("id"))
                            message = "انحذف التعليم من الذاكرة."
                        else:
                            raise ValueError("أمر التعلّم مو معروف.")
                        self.json_out(200, {"message":message})
                    except ValueError as error:
                        self.json_out(400, {"error":str(error)})
                elif self.path == "/api/continuity":
                    try:
                        action = req.get("action")
                        if action == "profile":
                            save_profile(db,req)
                            message = "انحفظ ملف الشخصية على هذا الجهاز."
                        elif action == "checkpoint":
                            save_point(db,req)
                            message = "انحفظ آخر قرار والخطوة الجاية."
                        elif action == "remove":
                            remove_point(db,req.get("id"))
                            message = "انحذفت نقطة المتابعة من القائمة."
                        else:
                            raise ValueError("أمر متابعة غير معروف.")
                        self.json_out(200, {"message":message})
                    except ValueError as error:
                        self.json_out(400, {"error":str(error)})
                else:
                    action = req.get("action")
                    value = req.get("value", "")
                    if action not in ("remember", "forget", "teach", "run") or not isinstance(value, str) or len(value) > 300:
                        self.json_out(400, {"error":"المهارة أو الإدخال غير مسموح."})
                        return
                    self.json_out(200, {"message":command(db, "/" + action + " " + value, self.server.db.parent)})
        else:
            self.json_out(404, {"error":"المسار غير موجود."})

    def event(self, value):
        self.wfile.write((json.dumps(value, ensure_ascii=False) + "\n").encode())
        self.wfile.flush()

    def chat(self, req):
        text, history = req.get("text"), req.get("history", [])
        if (not isinstance(text, str) or not text.strip() or len(text) > 1000
                or not isinstance(history, list) or len(history) > 4
                or any(not isinstance(m, dict) or m.get("role") not in ("user","assistant")
                       or not isinstance(m.get("content"), str) or len(m["content"]) > 1200 for m in history)):
            self.json_out(400, {"error":"الرسالة أو سياقها غير صالح."})
            return
        with closing(connect(self.server.db)) as db:
            remembered = local_fact(text) or recall(db, text) or procedure(db, text)
            if remembered is None:
                example = example_context(db, text)
                messages = [system_message(db, text, example)]
        if remembered is not None:
            self.headers_for(200, "application/x-ndjson; charset=utf-8")
            self.event({"delta":remembered})
            self.event({"done":True})
            return
        if not self.server.chat_slot.acquire(blocking=False):
            self.json_out(429, {"error":"أكو رد قيد التوليد. انتظر يخلص."})
            return
        try:
            messages += [{"role":m["role"],"content":m["content"]} for m in history]
            messages += [{"role":"user","content":text}]
            self.headers_for(200, "application/x-ndjson; charset=utf-8")
            try:
                if self.server.demo:
                    self.event({"delta":"هاي نسخة العرض، مو رد من نموذج فعلي. تقدر تجرّب الذاكرة والمهارات."})
                else:
                    if example:
                        self.event({"lesson":json.loads(example)["title"]})
                    for chunk in stream_chat(self.server.model, messages):
                        self.event({"delta":chunk})
                self.event({"done":True})
            except (ValueError, OSError, TypeError, AttributeError):
                try:
                    self.event({"error":"ما اكتمل الرد. تأكد أن النموذج المحلي شغّال."})
                except OSError:
                    pass
        finally:
            self.server.chat_slot.release()


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--port", type=int, default=8766)
    p.add_argument("--db", type=Path, default=Path.home()/".lin-starter"/"lin.db")
    p.add_argument("--model", default="qwen2.5:3b")
    p.add_argument("--demo", action="store_true")
    args = p.parse_args(argv)
    with closing(connect(args.db)):
        pass
    key = secrets.token_urlsafe(24)
    with Workspace(args.port,args.db,args.model,args.demo,key) as server:
        print(f"لين: {server.origin}\nمفتاح الجلسة: {key}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
