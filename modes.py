import random
import re
import games
import fixes
import batch1
import main as m
from main import *

TXT, DICE, NUM = {}, {}, {}
REF_RE = re.compile(r"@([A-Za-z0-9_]{3,32})|(?<!\d)(\d{6,15})(?!\d)")

_old_gate = m.gate
_old_on_game = games.on_game
_old_handle_pv = m.handle_pv


def people():
    return G.get("people", {})


def known_username(cid, d, un):
    un = un.lower()
    uid = d["unames"].get(un) or fixes.AUTH_UN.get((cid, un))
    if uid:
        return int(uid)
    for k, p in people().items():
        if (p.get("username") or "").lower() == un:
            return int(k)
    return None


def known_id(cid, d, uid):
    return str(uid) in d["names"] or (cid, uid) in fixes.AUTH_NAME or str(uid) in people()


def make_who(cid, d, uid, username=None):
    raw = d["names"].get(str(uid))
    name = None
    if raw:
        mt = re.match(r"^(.*?)\s*\(@(\w+)\)$", raw)
        name = mt.group(1) if mt else raw
        username = username or (mt.group(2) if mt else None)
    if not name:
        name = fixes.AUTH_NAME.get((cid, uid)) or people().get(str(uid), {}).get("name") or str(uid)
    return Who(uid, name, username or people().get(str(uid), {}).get("username") or None)


async def by_username(context, cid, d, un):
    uid = known_username(cid, d, un)
    if uid:
        return make_who(cid, d, uid, un)
    try:
        chat = await context.bot.get_chat("@" + un)
        if str(getattr(chat.type, "value", chat.type)) == "private":
            name = getattr(chat, "full_name", None) or getattr(chat, "first_name", None) or un
            return Who(chat.id, name, un)
    except Exception as e:
        logging.warning("username lookup failed: %s", e)
    return None


def refs_in(text):
    out = []
    for mt in REF_RE.finditer((text or "").translate(FA_DIGITS)):
        out.append(("u", mt.group(1)) if mt.group(1) else ("i", int(mt.group(2))))
    return out


def mostly_ref(text):
    rest = REF_RE.sub("", (text or "").translate(FA_DIGITS))
    return len(re.sub(r"[\s\W_]+", "", rest)) <= 15


def fuzzy(cid, d, words):
    cands = dict(d["names"])
    for (c2, u2), nm in fixes.AUTH_NAME.items():
        if c2 == cid:
            cands.setdefault(str(u2), nm)
    for w in words:
        w = w.lstrip("@").lower()
        if len(w) < 3:
            continue
        found = [k for k, v in cands.items() if w in v.lower()]
        if len(found) == 1:
            return make_who(cid, d, int(found[0]))
    return None


async def find_target(context, msg, d, args):
    cid = msg.chat_id
    plain = []
    for a in args or []:
        a2 = a.translate(FA_DIGITS).strip()
        if a2.startswith("@") and len(a2) > 1:
            w = await by_username(context, cid, d, a2[1:])
            return (w, None) if w else (None, a2)
        if a2.lstrip("-").isdigit() and len(a2.lstrip("-")) >= 6:
            return make_who(cid, d, int(a2)), None
        plain.append(a2)
    r = msg.reply_to_message
    if r is not None:
        text = r.text or r.caption or TXT.get((cid, r.message_id)) or ""
        refs = refs_in(text)
        if refs:
            first_missing = None
            for kind, val in refs:
                if kind == "u":
                    w = await by_username(context, cid, d, val)
                else:
                    w = make_who(cid, d, val) if known_id(cid, d, val) else None
                if w:
                    return w, None
                first_missing = first_missing or (f"@{val}" if kind == "u" else str(val))
            if mostly_ref(text):
                return None, first_missing
        if r.from_user is not None:
            return r.from_user, None
        hit = d["authors"].get(str(r.message_id)) or fixes.AUTH_MSG.get((cid, r.message_id))
        if hit:
            return Who(hit[0], hit[1], hit[2]), None
        logging.warning("REPLY WITHOUT USER: %s", str(r.to_dict())[:400])
        return None, None
    return fuzzy(cid, d, plain), None


async def ctx_target(update, context, d, args, protect=True):
    msg = update.effective_message
    target, missing = await find_target(context, msg, d, args)
    if target is None:
        if missing:
            await msg.reply_text(
                f"کاربر {missing} شناسایی نشد.\n\nراه‌حل:\n• از او بخواهید یک پیام در گروه بفرستد\n"
                "• یا آیدی عددی‌اش را بنویسید؛ مثال: سکوت 123456789"
            )
        else:
            await msg.reply_text(m.NEED_TARGET)
        return None
    if protect and await m.is_admin(context, msg.chat_id, target.id):
        await msg.reply_text(f"🛡 {target.full_name} مدیر است و در برابر این دستور محافظت می‌شود.")
        return None
    remember(d, target)
    return target


async def gate(update, context):
    chat, msg = update.effective_chat, update.effective_message
    if chat is not None and chat.type in GROUP_TYPES and msg is not None:
        text = msg.text or msg.caption
        if text and ("@" in text or re.search(r"\d{6}", text.translate(FA_DIGITS))):
            TXT[(chat.id, msg.message_id)] = text[:300]
            if len(TXT) > 5000:
                for k in list(TXT)[:500]:
                    TXT.pop(k, None)
    await _old_gate(update, context)


GMENU = [
    ("xo", "⭕❌ دوز"), ("rps", "✊✋✌️ سنگ‌کاغذ‌قیچی"), ("quiz", "🧠 مسابقه"),
    ("coin", "🪙 شیر یا خط"), ("dice", "🎲 تاس دونفره"), ("num", "🔢 حدس عدد"),
    ("top", "🏆 جدول امتیاز"),
]


def menu_kb():
    return Markup(grid([b(name, f"g:m:{k}") for k, name in GMENU]))


def num_kb():
    return Markup([[b(str(i), f"g:n:{i}") for i in range(r, r + 3)] for r in (1, 4, 7)])


async def c_menu(update, context, d, cmd, rest, args):
    await update.effective_message.reply_text("🎮 بازی‌ها\n\nیک بازی انتخاب کن:", reply_markup=menu_kb())


def trim(dct):
    if len(dct) > 200:
        for k in list(dct)[:50]:
            dct.pop(k, None)


async def on_game(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    kind = parts[1] if len(parts) > 1 else ""
    if kind not in ("m", "c", "d", "n"):
        return await _old_on_game(update, context)
    user, msg = q.from_user, q.message
    key = (msg.chat_id, msg.message_id)
    if kind == "m":
        await safe_answer(q)
        game = parts[2]
        d = chat_db(msg.chat_id) if msg.chat.type in GROUP_TYPES else None
        if game == "xo":
            await games.c_xo(update, context, d, "xo", "", [])
        elif game == "rps":
            await games.c_rps(update, context, d, "rps", "", [])
        elif game == "quiz":
            await games.c_quiz(update, context, d, "quiz", "", [])
        elif game == "top":
            await games.c_gtop(update, context, d, "gtop", "", [])
        elif game == "coin":
            await msg.reply_text("🪙 شیر یا خط\n\nروی دکمه بزن:", reply_markup=Markup([[b("🪙 بنداز", "g:c:0")]]))
        elif game == "dice":
            sent = await msg.reply_text(
                "🎲 تاس دونفره\n\nهر دو نفر دکمه‌ی «بنداز» را بزنند.", reply_markup=Markup([[b("🎲 بنداز", "g:d:0")]])
            )
            DICE[(sent.chat_id, sent.message_id)] = {"p": {}, "done": False}
            trim(DICE)
        elif game == "num":
            sent = await msg.reply_text("🔢 حدس عدد\n\nیک عدد بین ۱ تا ۹ انتخاب کرده‌ام. حدس بزن:", reply_markup=num_kb())
            NUM[(sent.chat_id, sent.message_id)] = {"n": random.randint(1, 9), "tries": 0, "done": False}
            trim(NUM)
    elif kind == "c":
        await safe_answer(q)
        res = random.choice(["شیر 🦁", "خط 🔢"])
        await games.put(
            msg, f"🪙 شیر یا خط\n\n{mention(user)} انداخت: {res}\n\nدوباره؟", Markup([[b("🪙 بنداز", "g:c:0")]])
        )
    elif kind == "d":
        st = DICE.get(key)
        if st is None or st["done"]:
            await safe_answer(q, "این بازی تمام شده است.", True)
            return
        if user.id in st["p"]:
            await safe_answer(q, "شما انداخته‌اید؛ منتظر نفر دوم باشید.", True)
            return
        await safe_answer(q)
        st["p"][user.id] = (mention(user), random.randint(1, 6))
        lines = "\n".join(f"🎲 {n}: {v}" for n, v in st["p"].values())
        if len(st["p"]) >= 2:
            st["done"] = True
            (n1, v1), (n2, v2) = list(st["p"].values())
            res = "🤝 مساوی شد!" if v1 == v2 else f"🏆 {n1 if v1 > v2 else n2} برنده شد!"
            await games.put(msg, f"🎲 تاس دونفره\n\n{lines}\n\n{res}", None)
        else:
            await games.put(
                msg, f"🎲 تاس دونفره\n\n{lines}\n\nمنتظر نفر دوم...", Markup([[b("🎲 بنداز", "g:d:0")]])
            )
    elif kind == "n":
        st = NUM.get(key)
        if st is None or st["done"]:
            await safe_answer(q, "این بازی تمام شده است.", True)
            return
        await safe_answer(q)
        k = int(parts[2])
        st["tries"] += 1
        if k == st["n"]:
            st["done"] = True
            await games.put(msg, f"🔢 حدس عدد\n\n✅ عدد {k} بود!\n🏆 {mention(user)} برنده شد (حدس شماره‌ی {st['tries']}).", None)
        else:
            hint = "بالاتر ⬆️" if k < st["n"] else "پایین‌تر ⬇️"
            await games.put(
                msg, f"🔢 حدس عدد ۱ تا ۹\n\nآخرین حدس: {mention(user)} ← {k} ({hint})\nتعداد حدس‌ها: {st['tries']}", num_kb()
            )


async def handle_pv(update, context):
    msg = update.effective_message
    if msg is not None and msg.text and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        if cmd == "game":
            await c_menu(update, context, None, cmd, rest, rest.split())
            return
    await _old_handle_pv(update, context)


m.ctx_target = ctx_target
m.gate = gate
m.handle_pv = handle_pv
games.on_game = on_game
games.c_games = c_menu
m.COMMANDS["games"] = (c_menu, 0)
m.COMMANDS["game"] = (c_menu, 0)
m.ALIASES["بازی"] = "games"
m.EXACT_ONLY.add("بازی")

if __name__ == "__main__":
    m.main()


#END
