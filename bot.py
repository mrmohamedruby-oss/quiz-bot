#!/usr/bin/env python3
"""Tree Tops quiz bot. Only dependency: requests. Token from env TELEGRAM_BOT_TOKEN."""
import os, json, random, re, time, csv, sys, requests

TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
if not TOKEN and __name__ == "__main__":
    sys.exit("Set TELEGRAM_BOT_TOKEN")
API = f"https://api.telegram.org/bot{TOKEN}/"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA = json.load(open(os.path.join(HERE, "questions.json"), encoding="utf-8"))
QUIZ_LEN = 10
UNIT_NAMES = {1: "Now and Then", 2: "Future Jobs", 3: "Famous Egyptians"}
LETTERS = "ABCD"

def norm(s):
    s = s.lower().replace("’", "'").replace("‘", "'")
    s = re.sub(r"[^a-z0-9' ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def vocab_questions(unit):
    items = [v for v in DATA["vocab"] if unit is None or v["unit"] == unit]
    pool = [v for v in DATA["vocab"] if not (v["word"].isupper() or len(v["word"]) <= 3)]
    out = []
    for v in items:
        word = v["word"].split("/")[0].strip()
        wrong_d = random.sample([x for x in pool if x["word"] != v["word"] and x["definition"]], 3)
        kind = random.choice(["w2d", "d2w", "a2w"])
        if kind == "w2d" and v["definition"]:
            opts = [v["definition"]] + [x["definition"] for x in wrong_d]
            q = f"What does '{word}' mean?"
        elif kind == "d2w":
            opts = [word] + [x["word"].split("/")[0].strip() for x in wrong_d]
            q = f"Which word fits this meaning?\n\"{v['definition']}\""
        elif v["arabic"]:
            opts = [word] + [x["word"].split("/")[0].strip() for x in wrong_d]
            q = f"Which English word means: {v['arabic']} ؟"
        else:
            continue
        correct = opts[0]
        random.shuffle(opts)
        out.append(dict(type="mcq", q=q, options=opts, answer=opts.index(correct)))
    return out

def exercise_questions(unit):
    out = []
    for e in DATA["exercises"]:
        if unit is not None and e["unit"] != unit:
            continue
        keys = sorted(e["options"])
        out.append(dict(type="mcq", q=e["q"], options=[e["options"][k] for k in keys],
                        answer=keys.index(e["answer"])))
    return out

def build_quiz(unit):
    ex = exercise_questions(unit); vo = vocab_questions(unit)
    random.shuffle(ex); random.shuffle(vo)
    nv = QUIZ_LEN // 2
    quiz = vo[:nv] + ex[:QUIZ_LEN - min(nv, len(vo))]
    if len(quiz) < QUIZ_LEN:
        quiz += (vo[nv:] + ex[QUIZ_LEN - min(nv, len(vo)):])[:QUIZ_LEN - len(quiz)]
    random.shuffle(quiz)
    return quiz[:QUIZ_LEN]

sessions = {}  # chat_id -> dict(unit, quiz, i, score, awaiting_text)

def call(method, **params):
    try:
        r = requests.post(API + method, json=params, timeout=60)
        return r.json()
    except Exception as e:
        print("api error", method, e, flush=True)
        return {}

def send(chat, text, kb=None):
    log("SEND", chat, text.replace("\n", " / ")[:300])
    p = dict(chat_id=chat, text=text)
    if kb: p["reply_markup"] = {"inline_keyboard": kb}
    return call("sendMessage", **p)

def menu(chat):
    kb = [[{"text": f"الوحدة {u}: {n}", "callback_data": f"u:{u}"}] for u, n in UNIT_NAMES.items()]
    kb.append([{"text": "كل الوحدات (مراجعة شاملة)", "callback_data": "u:0"}])
    send(chat, "أهلاً بيك في بوت امتحن نفسك 📚\nTree Tops - Primary 5\n\nاختار الوحدة اللي عايز تتمرن عليها:", kb)

def ask(chat):
    s = sessions[chat]; q = s["quiz"][s["i"]]; n = f"({s['i']+1}/{len(s['quiz'])})"
    if q["type"] == "mcq":
        text = f"{n}\n{q['q']}\n\n" + "\n".join(f"{LETTERS[i]}) {o}" for i, o in enumerate(q["options"]))
        kb = [[{"text": LETTERS[i], "callback_data": f"a:{s['i']}:{i}"} for i in range(len(q["options"]))]]
        s["awaiting_text"] = False
        send(chat, text, kb)

def feedback_and_next(chat, ok, correct_text):
    s = sessions[chat]
    if ok:
        s["score"] += 1
        send(chat, "✅ صح! برافو")
    else:
        send(chat, f"❌ غلط. الإجابة الصح:\n{correct_text}")
    s["i"] += 1
    if s["i"] < len(s["quiz"]):
        ask(chat)
    else:
        finish(chat)

def finish(chat):
    s = sessions.pop(chat); n = len(s["quiz"]); sc = s["score"]
    if sc == n: msg = "ممتاز جداً! 🏆"
    elif sc >= n * 0.7: msg = "شاطر! كمل كده 👏"
    elif sc >= n * 0.5: msg = "كويس، بس محتاج مراجعة بسيطة 💪"
    else: msg = "ذاكر الوحدة تاني وجرب مرة كمان 📖"
    send(chat, f"خلص الاختبار!\nدرجتك: {sc} من {n}\n{msg}",
         [[{"text": "🔁 اختبار تاني", "callback_data": f"u:{s['unit'] or 0}"}],
          [{"text": "📚 القائمة", "callback_data": "menu"}]])
    try:
        with open(os.path.join(HERE, "results.csv"), "a", newline="") as f:
            csv.writer(f).writerow([time.strftime("%Y-%m-%d %H:%M:%S"), chat, s.get("name", ""), s["unit"] or "all", sc, n])
    except Exception as e:
        print("log error", e, flush=True)

def start_quiz(chat, unit, name=""):
    unit = unit or None
    quiz = build_quiz(unit)
    if not quiz:
        send(chat, "مفيش أسئلة للوحدة دي لسه."); return
    sessions[chat] = dict(unit=unit, quiz=quiz, i=0, score=0, awaiting_text=False, name=name)
    send(chat, f"يلا نبدأ! {len(quiz)} أسئلة. الأسئلة بالإنجليزي 🎯")
    ask(chat)

def log(*a):
    with open(os.path.join(HERE, "events.log"), "a") as f:
        f.write(time.strftime("%H:%M:%S ") + " ".join(str(x) for x in a) + "\n")

SFILE = os.path.join(HERE, "sessions.json")
def save_sessions():
    json.dump({str(k): v for k, v in sessions.items()}, open(SFILE, "w"), ensure_ascii=False)
def load_sessions():
    if os.path.exists(SFILE):
        for k, v in json.load(open(SFILE)).items(): sessions[int(k)] = v

def on_message(m):
    log("MSG", m["chat"]["id"], repr(m.get("text")))
    chat = m["chat"]["id"]; text = (m.get("text") or "").strip()
    name = m["from"].get("first_name", "")
    if text.startswith("/start") or text.startswith("/menu"):
        sessions.pop(chat, None); menu(chat); return
    if text.startswith("/stop"):
        sessions.pop(chat, None); send(chat, "تم إيقاف الاختبار. ابعت /start للبدء من جديد."); return
    send(chat, "الاختبار كله بالضغط على الأزرار A / B / C / D. ابعت /start عشان تبدأ.")

def on_callback(c):
    chat = c["message"]["chat"]["id"]; data = c["data"]
    log("CB", chat, data)
    call("answerCallbackQuery", callback_query_id=c["id"])
    if data == "menu":
        menu(chat); return
    if data.startswith("u:"):
        start_quiz(chat, int(data[2:]), c["from"].get("first_name", "")); return
    if data.startswith("a:"):
        _, i, k = data.split(":"); i, k = int(i), int(k)
        s = sessions.get(chat)
        if not s or s["i"] != i: return  # stale or double tap
        q = s["quiz"][i]
        feedback_and_next(chat, k == q["answer"], f"{LETTERS[q['answer']]}) {q['options'][q['answer']]}")

def handle(u):
    try:
        if "message" in u: on_message(u["message"])
        elif "callback_query" in u: on_callback(u["callback_query"])
        save_sessions()
    except Exception as e:
        print("handler error", e, flush=True)

def run_polling():
    call("deleteWebhook")
    offset = None
    while True:
        r = call("getUpdates", offset=offset, timeout=30)
        for u in r.get("result", []):
            offset = u["update_id"] + 1
            handle(u)
        if not r: time.sleep(3)

def run_webhook(base_url):
    """For hosts that sleep when idle (Render free). Telegram calls us; any request wakes the host."""
    import hashlib, threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    path = "/hook/" + hashlib.sha256(TOKEN.encode()).hexdigest()[:32]
    lock = threading.Lock()
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):  # health check / keep-alive ping
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
        def do_HEAD(self):
            self.send_response(200); self.end_headers()
        def do_POST(self):
            if self.path != path:
                self.send_response(404); self.end_headers(); return
            n = int(self.headers.get("Content-Length", 0))
            try: u = json.loads(self.rfile.read(n))
            except Exception: u = {}
            self.send_response(200); self.end_headers(); self.wfile.write(b"ok")
            with lock: handle(u)
    r = call("setWebhook", url=base_url.rstrip("/") + path, allowed_updates=["message", "callback_query"])
    print("setWebhook:", r.get("ok"), flush=True)
    ThreadingHTTPServer(("0.0.0.0", int(os.environ.get("PORT", "10000"))), H).serve_forever()

def main():
    me = call("getMe"); print("bot:", me.get("result", {}).get("username"), flush=True)
    load_sessions()
    base = os.environ.get("WEBHOOK_BASE_URL") or os.environ.get("RENDER_EXTERNAL_URL")
    if base: run_webhook(base)
    else: run_polling()

if __name__ == "__main__":
    main()
