import re
import sys
import wallet
import batch1
import main as m
from main import *
from telegram.ext import CallbackQueryHandler as CQH

PAGE_ID = 9001
SHORT_DOMAINS = {
    "bit.ly", "tinyurl.com", "cutt.ly", "t.co", "goo.gl", "is.gd", "shorturl.at", "rb.gy", "rebrand.ly",
    "ow.ly", "buff.ly", "tiny.cc", "adf.ly", "clck.ru", "v.gd",
}
CARD_RE = re.compile(r"(?<!\d)([4-6](?:[ \-]?\d){15})(?!\d)")
IBAN_RE = re.compile(r"\bIR\s?\d{2}(?:[ \-]?\d){22}\b", re.I)
DOM_RE = re.compile(r"(?:https?://)?(?:www\.)?((?:[A-Za-z0-9](?:[A-Za-z0-9\-]*[A-Za-z0-9])?\.)+[A-Za-z]{2,})", re.I)

_old_add_warn = m.add_warn
_old_on_custom = m.on_custom
_old_post_init = m.post_init

if not any(c["id"] == PAGE_ID for c in G["btns"]["g"]):
    G["btns"]["g"].append({"id": PAGE_ID, "key": f"c{PAGE_ID}", "text": "🧰 امکانات ویژه", "kind": "text", "val": "x"})
    save()


def page(d, cid):
    days = d.get("x_warn_days", 0)
    doms = len(d.get("x_domains", []))
    text = (
        "🧰 امکانات ویژه\n\nهر دکمه‌ی مجازات را بزنید تا حالت بعدی انتخاب شود:\n"
        "▫️ خاموش  🗑 حذف  ⚠️ اخطار  🔇 سکوت  🚫 بن\n\n"
        "🌐 دامنه‌های مجاز: /allowdomain site.com و /disallowdomain site.com\n"
        f"دامنه‌های ثبت‌شده: {', '.join(d.get('x_domains', [])) or 'ندارد'}"
    )
    kb = Markup([
        [b(f"{ICONS[d.get('x_card', 0)]} ضد شماره کارت و شبا", f"w:c:{cid}")],
        [b(f"{ICONS[d.get('x_short', 0)]} ضد لینک کوتاه‌شده", f"w:s:{cid}")],
        [b(f"{ICONS[d.get('x_dom', 0)]} فقط دامنه‌های مجاز ({doms})", f"w:d:{cid}")],
        [b("➖", f"w:e-:{cid}"), b(f"⏳ انقضای اخطار: {str(days) + ' روز' if days else 'خاموش'}", f"w:e=:{cid}"), b("➕", f"w:e+:{cid}")],
        [b(f"📅 گزارش روزانه: {'روشن' if d.get('x_report') else 'خاموش'}", f"w:r:{cid}")],
        [b("◄ بازگشت", f"p:main:{cid}")],
    ])
    return text, kb


async def on_extras(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    try:
        cid = int(parts[2])
    except (IndexError, ValueError):
        return
    if not await m.is_admin(context, cid, q.from_user.id):
        await safe_answer(q, "فقط مدیران می‌توانند از پنل استفاده کنند.", True)
        return
    await safe_answer(q)
    d = chat_db(cid)
    act = parts[1]
    if act in ("c", "s", "d"):
        key = {"c": "x_card", "s": "x_short", "d": "x_dom"}[act]
        d[key] = (d.get(key, 0) + 1) % 5
    elif act in ("e+", "e-"):
        d["x_warn_days"] = max(0, min(60, d.get("x_warn_days", 0) + (1 if act == "e+" else -1)))
    elif act == "r":
        d["x_report"] = not d.get("x_report", False)
    save()
    text, kb = page(d, cid)
    await m.show(q, context, cid, text, kb)


async def on_custom(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if len(parts) > 2 and parts[1] == str(PAGE_ID):
        try:
            cid = int(parts[2])
        except ValueError:
            return
        if not await m.is_admin(context, cid, q.from_user.id):
            await safe_answer(q, "فقط مدیران می‌توانند از پنل استفاده کنند.", True)
            return
        await safe_answer(q)
        text, kb = page(chat_db(cid), cid)
        await m.show(q, context, cid, text, kb)
        return
    await _old_on_custom(update, context)


async def extra_filter(update, context):
    msg, chat, user = update.effective_message, update.effective_chat, update.effective_user
    if msg is None or chat is None or user is None or chat.type not in GROUP_TYPES or user.id == context.bot.id:
        return
    d = chat_db(chat.id)
    modes = (d.get("x_card", 0), d.get("x_short", 0), d.get("x_dom", 0))
    if not any(modes):
        return
    text = (msg.text or msg.caption or "").translate(FA_DIGITS)
    if not text:
        return
    if await m.is_admin(context, chat.id, user.id) or m.role_has(d, "special", user.id) or m.role_has(d, "exempt", user.id):
        return
    hit = None
    if modes[0] and (CARD_RE.search(text) or IBAN_RE.search(text)):
        hit = (modes[0], "ارسال شماره کارت یا شبا")
    if not hit and (modes[1] or modes[2]):
        domains = {x.lower() for x in DOM_RE.findall(text)}
        if modes[1]:
            bad = [x for x in domains if x in SHORT_DOMAINS]
            if bad:
                hit = (modes[1], f"لینک کوتاه‌شده ({bad[0]})")
        if not hit and modes[2] and domains:
            allowed = [x.lower() for x in d.get("x_domains", [])]
            bad = [x for x in domains if not any(x == a or x.endswith("." + a) for a in allowed)]
            if bad:
                hit = (modes[2], f"دامنه‌ی غیرمجاز ({bad[0]})")
    if not hit:
        return
    mode, reason = hit
    try:
        await msg.delete()
    except Exception:
        pass
    bump(d, "deleted")
    if mode >= 2:
        await m.punish(context, chat.id, user, d, mode, reason)


async def c_domain(update, context, d, cmd, rest, args):
    msg = update.effective_message
    dom = (args[0] if args else "").lower().replace("https://", "").replace("http://", "").split("/")[0]
    dom = dom[4:] if dom.startswith("www.") else dom
    if "." not in dom:
        await msg.reply_text("مثال: /allowdomain example.com")
        return
    lst = d.setdefault("x_domains", [])
    if cmd == "allowdomain" and dom not in lst:
        lst.append(dom)
    elif cmd == "disallowdomain" and dom in lst:
        lst.remove(dom)
    save()
    await msg.reply_text("✅ انجام شد.\nدامنه‌های مجاز: " + (", ".join(lst) or "ندارد"))


async def add_warn(context, cid, user, d, reason=""):
    d.setdefault("x_warn_ts", {})[str(user.id)] = time.time()
    await _old_add_warn(context, cid, user, d, reason)


async def send_report(app, gid, d):
    s = sum_stats(d, 24)
    top = sorted(d["ustat"].items(), key=lambda x: -x[1].get("m", 0))[:3]
    names = "\n".join(f"{i}. {label(d, int(u))} — {v.get('m', 0)} پیام (کل)" for i, (u, v) in enumerate(top, 1)) or "—"
    await app.bot.send_message(
        gid,
        f"📅 گزارش امروز گروه\n\nپیام‌ها: {s.get('msgs', 0)}\nپیام‌های پاک‌شده: {s.get('deleted', 0)}\n"
        f"ورود: {s.get('joins', 0)} | خروج: {s.get('leaves', 0)}\nاخطار: {s.get('warns', 0)} | بن: {s.get('bans', 0)}\n\n"
        f"🏆 فعال‌ترین‌ها:\n{names}",
    )


async def x_loop(app):
    await asyncio.sleep(90)
    while True:
        try:
            now = time.time()
            ir = datetime.now(timezone(timedelta(minutes=210)))
            hm, day = ir.strftime("%H:%M"), ir.strftime("%Y-%m-%d")
            for gid in groups():
                d = DB[gid]
                days = d.get("x_warn_days", 0)
                if days and d.get("warns"):
                    ts = d.setdefault("x_warn_ts", {})
                    changed = False
                    for uid in list(d["warns"]):
                        if now - ts.setdefault(uid, now) > days * 86400:
                            d["warns"].pop(uid, None)
                            ts.pop(uid, None)
                            changed = True
                    if changed:
                        save()
                if d.get("x_report") and hm == "23:55" and d.get("x_report_day") != day:
                    d["x_report_day"] = day
                    save()
                    await send_report(app, int(gid), d)
        except Exception as e:
            logging.warning("extras loop: %s", e)
        await asyncio.sleep(60)


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(MessageHandler(filters.ChatType.GROUPS, extra_filter), group=3)
    app.add_handler(CQH(on_extras, pattern=r"^w:"))
    spawn(x_loop(app))


for _mod in list(sys.modules.values()):
    try:
        if getattr(_mod, "add_warn", None) is _old_add_warn:
            _mod.add_warn = add_warn
    except Exception:
        pass
m.on_custom = on_custom
m.post_init = post_init
m.COMMANDS["allowdomain"] = (c_domain, 1)
m.COMMANDS["disallowdomain"] = (c_domain, 1)
m.HELP["locks"] += (
    "\n\n🧰 «پنل ← امکانات ویژه»: ضد شماره کارت و شبا، ضد لینک کوتاه‌شده، فقط دامنه‌های مجاز "
    "(/allowdomain)، انقضای اخطار و گزارش روزانه."
)

if __name__ == "__main__":
    m.main()


#END
