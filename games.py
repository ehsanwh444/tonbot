import random
import control
import main as m
from main import *
from telegram.ext import CallbackQueryHandler as CQH

GAMES, QUIZ = {}, {}
WINS = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
RPS = ["✊ سنگ", "✋ کاغذ", "✌️ قیچی"]
QUESTIONS = [
    ("پایتخت ایران کدام شهر است؟", ["تهران", "اصفهان", "شیراز", "تبریز"], 0),
    ("حاصل ۷×۸ چند است؟", ["۵۴", "۵۶", "۶۳", "۴۸"], 1),
    ("بزرگ‌ترین سیاره‌ی منظومه‌ی شمسی کدام است؟", ["زحل", "مشتری", "نپتون", "زمین"], 1),
    ("در یک دقیقه چند ثانیه وجود دارد؟", ["۶۰", "۱۰۰", "۳۰", "۱۲۰"], 0),
    ("فرمول شیمیایی آب کدام است؟", ["CO2", "H2O", "O2", "NaCl"], 1),
    ("پایتخت افغانستان کدام است؟", ["کابل", "هرات", "قندهار", "مزار شریف"], 0),
    ("چند ماه از سال میلادی ۳۱ روز دارند؟", ["۵", "۶", "۷", "۸"], 2),
    ("سریع‌ترین حیوان خشکی کدام است؟", ["شیر", "یوزپلنگ", "اسب", "گرگ"], 1),
    ("حاصل ۱۵+۲۷ چند است؟", ["۴۲", "۴۱", "۴۳", "۳۸"], 0),
    ("بزرگ‌ترین اقیانوس جهان کدام است؟", ["اطلس", "هند", "آرام", "منجمد شمالی"], 2),
    ("کدام عدد اول است؟", ["۹", "۱۵", "۱۷", "۲۱"], 2),
    ("کدام سیاره به «سیاره‌ی سرخ» معروف است؟", ["زهره", "مریخ", "عطارد", "اورانوس"], 1),
]


def xo_kb(st):
    mark = {None: "⬜", "x": "❌", "o": "⭕"}
    return Markup([[b(mark[st["b"][r * 3 + c]], f"g:x:{r * 3 + c}") for c in range(3)] for r in range(3)])


def xo_text(st, note=""):
    wait = "⏳ منتظر حریف"
    head = f"⭕❌ دوز\n\n❌ {st['n'].get('x') or wait}\n⭕ {st['n'].get('o') or wait}\n\n"
    return head + (note or f"نوبت: {'❌' if st['t'] == 'x' else '⭕'}")


async def put(msg, text, kb):
    try:
        await msg.get_bot().edit_message_text(text, chat_id=msg.chat_id, message_id=msg.message_id, reply_markup=kb)
    except Exception as e:
        logging.warning("game edit failed: %s", e)


async def c_xo(update, context, d, cmd, rest, args):
    msg, user = update.effective_message, update.effective_user
    st = {"b": [None] * 9, "x": user.id, "o": None, "t": "x", "n": {"x": mention(user)}}
    sent = await msg.reply_text(xo_text(st), reply_markup=xo_kb(st))
    GAMES[(sent.chat_id, sent.message_id)] = st
    if len(GAMES) > 200:
        for k in list(GAMES)[:50]:
            GAMES.pop(k, None)


def rps_kb():
    return Markup([[b("✊", "g:r:0"), b("✋", "g:r:1"), b("✌️", "g:r:2")]])


async def c_rps(update, context, d, cmd, rest, args):
    await update.effective_message.reply_text("✊✋✌️ سنگ، کاغذ، قیچی\n\nیکی را انتخاب کن:", reply_markup=rps_kb())


async def c_quiz(update, context, d, cmd, rest, args):
    msg = update.effective_message
    q_, options, ans = random.choice(QUESTIONS)
    order = list(range(4))
    random.shuffle(order)
    rows = [[b(options[i], f"g:q:{pos}")] for pos, i in enumerate(order)]
    sent = await msg.reply_text(f"🧠 مسابقه\n\n{q_}", reply_markup=Markup(rows))
    QUIZ[(sent.chat_id, sent.message_id)] = {"ans": order.index(ans), "opts": [options[i] for i in order], "done": False, "q": q_}
    if len(QUIZ) > 200:
        for k in list(QUIZ)[:50]:
            QUIZ.pop(k, None)


async def c_gtop(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if d is None:
        await msg.reply_text("جدول امتیاز مخصوص گروه‌هاست.")
        return
    items = sorted(d.get("gscore", {}).items(), key=lambda x: -x[1])[:10]
    body = "\n".join(f"{i}. {label(d, int(u))} — {n} امتیاز" for i, (u, n) in enumerate(items, 1))
    await msg.reply_text("🏆 جدول امتیاز بازی‌ها\n\n" + (body or "هنوز امتیازی ثبت نشده است."))


async def c_games(update, context, d, cmd, rest, args):
    await update.effective_message.reply_text(
        "🎮 بازی‌ها\n\n⭕❌ /xo ← دوز دونفره\n✊✋✌️ /rps ← سنگ، کاغذ، قیچی با ربات\n"
        "🧠 /quiz ← مسابقه‌ی چهارگزینه‌ای (امتیاز می‌گیری)\n🏆 /gtop ← جدول امتیاز گروه"
    )


async def on_game(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    kind, user, msg = parts[1], q.from_user, q.message
    key = (msg.chat_id, msg.message_id)
    if kind == "x":
        st = GAMES.get(key)
        if st is None or st.get("end"):
            await safe_answer(q, "این بازی تمام شده است.", True)
            return
        cell = int(parts[2])
        if st["o"] is None and user.id != st["x"]:
            st["o"] = user.id
            st["n"]["o"] = mention(user)
        if user.id not in (st["x"], st["o"]):
            await safe_answer(q, "شما بازیکن این بازی نیستید.", True)
            return
        if (st["t"] == "x") != (user.id == st["x"]):
            await safe_answer(q, "نوبت شما نیست.", True)
            return
        if st["b"][cell]:
            await safe_answer(q, "این خانه پر است.", True)
            return
        await safe_answer(q)
        st["b"][cell] = st["t"]
        if any(all(st["b"][i] == st["t"] for i in w) for w in WINS):
            st["end"] = True
            await put(msg, xo_text(st, f"🏆 برنده: {'❌' if st['t'] == 'x' else '⭕'} {st['n'][st['t']]}"), xo_kb(st))
        elif all(st["b"]):
            st["end"] = True
            await put(msg, xo_text(st, "🤝 مساوی شد!"), xo_kb(st))
        else:
            st["t"] = "o" if st["t"] == "x" else "x"
            await put(msg, xo_text(st), xo_kb(st))
    elif kind == "r":
        await safe_answer(q)
        mine, bot_ = int(parts[2]), random.randint(0, 2)
        res = ["🤝 مساوی شد!", f"🏆 {mention(user)} برد!", "🤖 ربات برد!"][(mine - bot_) % 3]
        await put(msg, f"✊✋✌️ سنگ، کاغذ، قیچی\n\n{mention(user)}: {RPS[mine]}\n🤖 ربات: {RPS[bot_]}\n\n{res}\n\nدوباره انتخاب کن:", rps_kb())
    elif kind == "q":
        st = QUIZ.get(key)
        if st is None or st["done"]:
            await safe_answer(q, "این مسابقه تمام شده است.", True)
            return
        pos = int(parts[2])
        if pos != st["ans"]:
            await safe_answer(q, "❌ اشتباه است!", True)
            return
        await safe_answer(q)
        st["done"] = True
        extra = ""
        if msg.chat.type in GROUP_TYPES:
            d = chat_db(msg.chat_id)
            remember(d, user)
            sc = d.setdefault("gscore", {})
            sc[str(user.id)] = sc.get(str(user.id), 0) + 1
            extra = f"\n⭐ امتیاز شما: {sc[str(user.id)]}"
            save()
        await put(msg, f"🧠 مسابقه\n\n{st['q']}\n\n✅ پاسخ: {st['opts'][st['ans']]}\n🏆 {mention(user)} درست جواب داد!{extra}", None)


_old_post_init = m.post_init
_old_handle_pv = m.handle_pv


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(CQH(on_game, pattern=r"^g:"))


async def handle_pv(update, context):
    msg = update.effective_message
    if msg is not None and msg.text and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        if cmd in ("rps", "quiz", "games"):
            await {"rps": c_rps, "quiz": c_quiz, "games": c_games}[cmd](update, context, None, cmd, rest, rest.split())
            return
    await _old_handle_pv(update, context)


m.post_init = post_init
m.handle_pv = handle_pv
m.COMMANDS.update({"xo": (c_xo, 0), "rps": (c_rps, 0), "quiz": (c_quiz, 0), "gtop": (c_gtop, 0), "games": (c_games, 0)})
m.ALIASES.update({"دوز": "xo", "سنگ کاغذ قیچی": "rps", "مسابقه": "quiz", "بازی‌ها": "games", "امتیاز بازی": "gtop"})
m.EXACT_ONLY.update({"دوز", "سنگ کاغذ قیچی", "مسابقه", "بازی‌ها", "امتیاز بازی"})

if __name__ == "__main__":
    m.main()


#END
