import httpx
import re
import wallet
import walletfix
import finder
import shop
import main as m
from main import *
from batch1 import esc, send_rich
from telegram import KeyboardButton, ReplyKeyboardMarkup

try:
    from telegram import KeyboardButtonRequestUsers
except ImportError:
    KeyboardButtonRequestUsers = None

OFFICIAL = "https://api.kuark.ir"
PROXY = "https://k.zetser.ir"
SAVE_N = [0]
G.setdefault("people", {})

_old_gate = m.gate
_old_on_owner = m.on_owner
_old_pv_state = m.pv_state
_old_handle_pv = m.handle_pv
_old_post_init = m.post_init
FD_ACTS = {"fd", "fds", "fdl", "fdh", "fdp", "fdc"}


def person_name(d):
    return " ".join(x for x in (d.get("first_name"), d.get("last_name")) if x).strip()


def walk(obj, out):
    if isinstance(obj, dict):
        if "id" in obj and "is_bot" in obj and ("first_name" in obj or "username" in obj):
            if not obj.get("is_bot"):
                out.append((obj["id"], person_name(obj), obj.get("username")))
        elif "user_id" in obj and "phone_number" in obj:
            out.append((obj["user_id"], person_name(obj), None))
        for v in obj.values():
            walk(v, out)
    elif isinstance(obj, list):
        for v in obj:
            walk(v, out)


def put_person(uid, name, un):
    try:
        uid = int(uid)
    except (TypeError, ValueError):
        return False
    if uid <= 0:
        return False
    cur = G["people"].get(str(uid)) or {}
    new = {"name": name or cur.get("name", ""), "username": un or cur.get("username", "")}
    if cur == new:
        return False
    G["people"][str(uid)] = new
    SAVE_N[0] += 1
    if SAVE_N[0] % 20 == 0:
        save()
    return True


def harvest(update):
    try:
        chat = update.effective_chat
        if chat is not None and chat.type in GROUP_TYPES and G.get("restrict") and str(chat.id) not in G.get("allow", []):
            return
        out = []
        walk(update.to_dict(), out)
        for uid, name, un in out:
            put_person(uid, name, un)
    except Exception as e:
        logging.warning("harvest failed: %s", e)


async def gate(update, context):
    harvest(update)
    await _old_gate(update, context)


async def raw_call(base, method, params=None):
    url = f"{base}/bot{TOKEN}/{method}"
    try:
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(url, data=params or {})
        return r.status_code, r.text
    except Exception as e:
        return 0, wallet.scrub(e)


def from_json(text):
    try:
        js = json.loads(text)
    except Exception:
        return []
    res = js.get("result") if isinstance(js, dict) else None
    out = []
    if isinstance(res, dict):
        walk(res, out)
        if not out and "id" in res and res.get("type") in (None, "private") and "title" not in res:
            out.append((res["id"], person_name(res), res.get("username")))
    return out


def norm_query(text):
    parts = text.strip().translate(FA_DIGITS).split()
    s = parts[0] if parts else ""
    if "/" in s:
        segs = [x for x in s.split("?")[0].split("/") if x]
        s = segs[-1] if segs else ""
    if s.endswith("@") and len(s) > 1:
        s = s[:-1]
    return s.lstrip("@").lstrip("+").lower()


async def lookup(context, q):
    results = []
    for uid, p in finder.search(q):
        results.append({"id": uid, "name": p.get("name", ""), "username": p.get("username", ""), "source": "ثبت‌شده در ربات"})
    if results or not (q.isdigit() or re.fullmatch(r"[a-z0-9_]{3,32}", q)):
        return results
    target = int(q) if q.isdigit() else "@" + q
    try:
        chat = await context.bot.get_chat(target)
        if str(getattr(chat.type, "value", chat.type)) == "private":
            name = getattr(chat, "full_name", None) or getattr(chat, "first_name", None) or ""
            results.append({"id": chat.id, "name": name, "username": getattr(chat, "username", "") or "", "source": "پرسیده از کوارک"})
    except Exception as e:
        logging.warning("get_chat lookup failed: %s", wallet.scrub(e)[:100])
    if not results:
        for base, label_ in ((OFFICIAL, "API کوارک"), (PROXY, "API واسط")):
            code, body = await raw_call(base, "getChat", {"chat_id": str(target)})
            for uid, name, un in from_json(body):
                results.append({"id": uid, "name": name, "username": un or "", "source": label_})
            if results:
                break
    for r in results:
        put_person(r["id"], r["name"], r["username"])
    save()
    return results


def block(uid, name, un, html, source=""):
    handle = f"@{un}" if un else "ندارد"
    name = name or "—"
    if html:
        s = f"آیدی: {esc(handle)}\nآیدی عددی: <code>{uid}</code>\nنام: {esc(name)}"
        return s + (f"\nمنبع: {esc(source)}" if source else "")
    s = f"آیدی: {handle}\nآیدی عددی: {uid}\nنام: {name}"
    return s + (f"\nمنبع: {source}" if source else "")


async def do_find(context, chat_id, query):
    q = norm_query(query)
    if not q:
        await context.bot.send_message(chat_id, "یوزرنیم یا آیدی عددی را بفرستید. مثال: @renjr")
        return
    results = await lookup(context, q)
    if results:
        h = "\n\n".join(block(r["id"], r["name"], r["username"], True, r["source"]) for r in results[:5])
        p = "\n\n".join(block(r["id"], r["name"], r["username"], False, r["source"]) for r in results[:5])
        await send_rich(context.bot, chat_id, "🔎 نتیجه‌ی جستجو\n\n" + h, "🔎 نتیجه‌ی جستجو\n\n" + p)
        return
    await context.bot.send_message(
        chat_id,
        f"🔎 «{q}» پیدا نشد.\n\nربات فقط کسانی را می‌شناسد که در گروه‌های فعال پیام داده‌اند، با ربات کار کرده‌اند "
        "یا کوارک آن‌ها را نشان داده است. راه‌های دیگر:",
        reply_markup=Markup([[b("🔗 لینک ثبت آیدی", "o:fdl")], [b("📤 راه‌های دیگر", "o:fdh")]]),
    )


async def run_probe(context, chat_id, q):
    cands = [
        ("getMe", {}), ("getChat", {"chat_id": "@" + q}), ("getUser", {"username": q}),
        ("getUserByUsername", {"username": q}), ("resolveUsername", {"username": q}),
        ("searchUser", {"query": q}), ("getChatMemberCount", {"chat_id": "@" + q}),
    ]
    lines = []
    for base, name in ((OFFICIAL, "kuark"), (PROXY, "zetser")):
        for method, params in cands:
            code, body = await raw_call(base, method, params)
            lines.append(f"{name} | {method} | {code} | {re.sub(r'[\s]+', ' ', wallet.scrub(body))[:70]}")
            await asyncio.sleep(0.2)
    text = "🧪 تشخیص API\n\n" + "\n".join(lines)
    for i in range(0, len(text), 3500):
        await context.bot.send_message(chat_id, text[i:i + 3500])


async def send_pick(context, chat_id):
    if KeyboardButtonRequestUsers is None:
        await context.bot.send_message(chat_id, "نسخه‌ی کتابخانه این قابلیت را ندارد.")
        return
    try:
        kb = ReplyKeyboardMarkup(
            [[KeyboardButton("👤 انتخاب کاربر", request_users=KeyboardButtonRequestUsers(request_id=1, user_is_bot=False, max_quantity=5))]],
            resize_keyboard=True, one_time_keyboard=True,
        )
        await context.bot.send_message(chat_id, "روی دکمه‌ی پایین بزنید و کاربر را انتخاب کنید:", reply_markup=kb)
    except Exception as e:
        await context.bot.send_message(chat_id, f"❌ کوارک این دکمه را نپذیرفت: {wallet.scrub(e)[:120]}")


async def on_owner_msg(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is None or user is None or user.id != OWNER_ID:
        return
    found, notes = [], []
    fo = getattr(msg, "forward_origin", None)
    if fo is not None:
        su = getattr(fo, "sender_user", None)
        if su is not None and not su.is_bot:
            found.append((su.id, su.full_name, su.username))
        elif getattr(fo, "sender_user_name", None):
            notes.append(f"فرستنده‌ی «{fo.sender_user_name}» آیدی‌اش را پنهان کرده است (تنظیمات حریم خصوصی).")
        else:
            ch = getattr(fo, "chat", None) or getattr(fo, "sender_chat", None)
            if ch is not None:
                notes.append(f"این پیام از «{getattr(ch, 'title', '') or ch.id}» است؛ آیدی: {ch.id}")
    ff = getattr(msg, "forward_from", None)
    if ff is not None and not ff.is_bot:
        found.append((ff.id, ff.full_name, ff.username))
    contact = getattr(msg, "contact", None)
    if contact is not None:
        name = " ".join(x for x in (contact.first_name, contact.last_name) if x)
        if contact.user_id:
            found.append((contact.user_id, name, None))
        else:
            notes.append(f"مخاطب «{name}» آیدی کوارک ندارد یا ربات آن را نمی‌بیند.")
    us = getattr(msg, "users_shared", None)
    if us is not None:
        for su in us.users:
            found.append((su.user_id, " ".join(x for x in (su.first_name, su.last_name) if x), su.username))
    if not found and not notes:
        return
    for uid, name, un in found:
        put_person(uid, name, un)
    if found:
        save()
        h = "\n\n".join(block(u, n, un, True) for u, n, un in found)
        p = "\n\n".join(block(u, n, un, False) for u, n, un in found)
        await send_rich(context.bot, msg.chat_id, "🔎 آیدی پیدا شد\n\n" + h, "🔎 آیدی پیدا شد\n\n" + p)
    if notes:
        await msg.reply_text("\n".join(notes))


def menu_text():
    return (
        "🔎 پیدا کردن آیدی عددی\n\n"
        f"کاربران شناخته‌شده: {len(G['people'])}\n\n"
        "یوزرنیم، اسم یا آیدی را بفرستید؛ یا پیام/مخاطب او را برای ربات فوروارد کنید. "
        "کاربرانی که ربات ندیده باشد فقط با روش‌های «راه‌های دیگر» پیدا می‌شوند."
    )


def menu_kb():
    return Markup([
        [b("🔍 جستجوی یوزرنیم یا آیدی", "o:fds")],
        [b("👤 انتخاب کاربر", "o:fdc"), b("🔗 لینک ثبت آیدی", "o:fdl")],
        [b("📤 راه‌های دیگر", "o:fdh"), b("🧪 تشخیص API", "o:fdp")],
        [b("◄ بازگشت", "o:main")],
    ])


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or act not in FD_ACTS:
        return await _old_on_owner(update, context)
    await safe_answer(q)
    chat_id = q.message.chat_id
    if act == "fd":
        await show_pv(q, context, menu_text(), menu_kb())
    elif act == "fds":
        context.user_data["await"] = {"step": "find"}
        await context.bot.send_message(chat_id, "🔎 یوزرنیم، اسم یا آیدی عددی را بفرستید.\nمثال: @renjr\n(برای لغو: /cancel)")
    elif act == "fdl":
        await context.bot.send_message(
            chat_id,
            "🔗 لینک ثبت آیدی\n\nاین لینک را برای کسی که آیدی‌اش را می‌خواهی بفرست:\n"
            f"{shop.BOT_LINK}?start=id\n\nوقتی لینک را باز کند و Start بزند، آیدی عددی‌اش ثبت می‌شود و برایت می‌آید.",
        )
    elif act == "fdh":
        await show_pv(
            q, context,
            "📤 راه‌های پیدا کردن آیدی کسی که ربات نمی‌شناسد\n\n"
            "1️⃣ پیام او را (از هر جا) برای ربات فوروارد کن؛ اگر حریم خصوصی‌اش اجازه بدهد آیدی می‌آید.\n"
            "2️⃣ مخاطب او را برای ربات بفرست (Share Contact).\n"
            "3️⃣ از «👤 انتخاب کاربر» یا /pick استفاده کن (اگر کوارک پشتیبانی کند).\n"
            "4️⃣ لینک ثبت آیدی را برایش بفرست؛ وقتی ربات را باز کند ثبت می‌شود.\n"
            "5️⃣ اگر در یکی از گروه‌های مجاز پیام بدهد، خودکار ثبت می‌شود.\n"
            "6️⃣ اگر یوزرنیم عمومی دارد، ربات از خود کوارک می‌پرسد (بسته به API کوارک).",
            Markup([[b("◄ بازگشت", "o:fd")]]),
        )
    elif act == "fdp":
        context.user_data["await"] = {"step": "probe"}
        await context.bot.send_message(chat_id, "یک یوزرنیم عمومی بفرستید تا متدهای API تست شوند.\nمثال: @renjr\n(برای لغو: /cancel)")
    elif act == "fdc":
        await send_pick(context, chat_id)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    st = context.user_data.get("await")
    if user.id == OWNER_ID and st and st.get("step") == "probe" and msg is not None and msg.text:
        text = msg.text.strip()
        context.user_data.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        q = norm_query(text)
        if not q:
            await msg.reply_text("یوزرنیم معتبر نیست.")
            return True
        await msg.reply_text("⏳ در حال تست متدها...")
        await run_probe(context, msg.chat_id, q)
        return True
    return await _old_pv_state(update, context)


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        if user.id != OWNER_ID and cmd == "start" and rest.strip().lower() == "id":
            put_person(user.id, user.full_name, user.username)
            save()
            h, p = block(user.id, user.full_name, user.username, True), block(user.id, user.full_name, user.username, False)
            await send_rich(context.bot, msg.chat_id, "🆔 آیدی شما ثبت شد\n\n" + h, "🆔 آیدی شما ثبت شد\n\n" + p)
            await send_rich(context.bot, OWNER_ID, "📥 یک کاربر آیدی خود را ثبت کرد\n\n" + h, "📥 یک کاربر آیدی خود را ثبت کرد\n\n" + p)
            return
        if user.id == OWNER_ID:
            if cmd == "pick":
                await send_pick(context, msg.chat_id)
                return
            if cmd == "probe":
                q = norm_query(rest)
                if not q:
                    await msg.reply_text("مثال: /probe @renjr")
                    return
                await msg.reply_text("⏳ در حال تست متدها...")
                await run_probe(context, msg.chat_id, q)
                return
            if cmd == "idlink":
                await context.bot.send_message(msg.chat_id, f"{shop.BOT_LINK}?start=id")
                return
    await _old_handle_pv(update, context)


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE, on_owner_msg), group=4)


finder.do_find = do_find
m.gate = gate
m.on_owner = on_owner
m.pv_state = pv_state
m.handle_pv = handle_pv
m.post_init = post_init

if __name__ == "__main__":
    m.main()


#END
