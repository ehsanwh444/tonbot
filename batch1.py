import ast
import html as html_lib
import operator
import sys
import perms
import shop
import panel
import owner2
import btnfix
import fixes
import main as m
from main import *

IR = timezone(timedelta(minutes=210))
START_TIME = time.time()
BACKUP_AT = "03:30"
HTML_MARK = "\u2063\u2063"
ERR = {"count": 0, "last": 0}
DEFAULT_FAQ = (
    "❓ سوالات متداول\n\n"
    "1️⃣ اشتراک چطور فعال می‌شود؟\nپلن را انتخاب کنید، پرداخت کنید و لینک گروه را بفرستید.\n\n"
    "2️⃣ ربات چه دسترسی‌هایی لازم دارد؟\nادمین با دسترسی حذف پیام و محدود کردن اعضا.\n\n"
    "3️⃣ اگر گروه عوض شد؟\nگروه قبلی را از منوی اشتراک حذف و گروه جدید را ثبت کنید.\n\n"
    "4️⃣ پشتیبانی؟\nدکمه‌ی «پشتیبانی» را بزنید."
)
G.setdefault("faq", DEFAULT_FAQ)
G.setdefault("reminders", [])
G.setdefault("support", {})
G.setdefault("scam", [])
G.setdefault("copy_mode", "html")
G.setdefault("last_backup", "")
G.setdefault("last_backup_day", "")

_old_handle_pv = m.handle_pv
_old_pv_state = m.pv_state
_old_on_owner = m.on_owner
_old_owner_kb = m.owner_kb
_old_on_shop = shop.on_shop
_old_menu = shop.menu
_old_post_init = m.post_init
_old_on_error = m.on_error
_old_show = m.show
_old_list_text = m.list_text
_old_add_warn = m.add_warn
_old_punish = m.punish


def esc(s):
    return html_lib.escape(str(s or ""))


def use_html():
    return G.get("copy_mode", "html") == "html"


def split_name(d, uid):
    raw = d["names"].get(str(uid), "")
    mt = re.match(r"^(.*?)\s*\(@(\w+)\)$", raw)
    if mt:
        return mt.group(1) or "—", mt.group(2)
    return raw or "—", None


def user_block(d, uid, html=True):
    name, uname = split_name(d, uid)
    handle = f"@{uname}" if uname else "ندارد"
    if html:
        return f"آیدی: {esc(handle)}\nآیدی عددی: <code>{uid}</code>\nنام: {esc(name)}"
    return f"آیدی: {handle}\nآیدی عددی: {uid}\nنام: {name}"


async def send_rich(bot, chat_id, html_text, plain_text):
    if use_html():
        try:
            return await bot.send_message(chat_id, html_text, parse_mode="HTML")
        except Exception as e:
            logging.warning("html send failed: %s", e)
    return await bot.send_message(chat_id, plain_text)


def record_scam(d, gid, uid, action, reason):
    name, uname = split_name(d, uid)
    G["scam"].append({
        "uid": uid, "name": name, "username": uname or "", "gid": str(gid),
        "action": action, "reason": reason, "ts": time.time(),
    })
    if len(G["scam"]) > 300:
        del G["scam"][:50]
    save()


async def report(context, cid, d, uid, title, reason, action):
    record_scam(d, cid, uid, action, reason)
    html_text = f"{title}\n{user_block(d, uid, True)}\nدلیل: {esc(reason)}"
    plain_text = f"{title}\n{user_block(d, uid, False)}\nدلیل: {reason}"
    await send_rich(context.bot, cid, html_text, plain_text)


async def add_warn(context, cid, user, d, reason=""):
    remember(d, user)
    key = str(user.id)
    n = d["warns"].get(key, 0) + 1
    bump(d, "warns")
    if n < d["warn_max"]:
        d["warns"][key] = n
        save()
        text = f"⚠️ اخطار {n} از {d['warn_max']} برای {label(d, user.id)}"
        if reason:
            text += f"\nدلیل: {reason}"
        await context.bot.send_message(cid, text)
        return
    d["warns"].pop(key, None)
    if d["warn_act"] == "ban":
        await m.do_ban(context, cid, user, d)
        title, action = "🚫 به‌دلیل رسیدن به سقف اخطار بن شد", "ban"
    else:
        d["muted"][key] = time.time() + 86400
        title, action = "🔇 به‌دلیل رسیدن به سقف اخطار ۲۴ ساعت سکوت شد", "mute"
    save()
    await report(context, cid, d, user.id, title, reason or "رسیدن به سقف اخطار", action)


async def punish(context, cid, user, d, mode, reason):
    remember(d, user)
    if mode == 2:
        await add_warn(context, cid, user, d, reason)
    elif mode == 3:
        d["muted"][str(user.id)] = time.time() + d["mute_min"] * 60
        save()
        await report(context, cid, d, user.id, f"🔇 سکوت {d['mute_min']} دقیقه‌ای", reason, "mute")
    elif mode == 4:
        await m.do_ban(context, cid, user, d)
        save()
        await report(context, cid, d, user.id, "🚫 کاربر بن شد", reason, "ban")


async def show(query, context, cid, text, markup):
    pm = None
    if text.startswith(HTML_MARK):
        text, pm = text[len(HTML_MARK):], "HTML"
    msg = query.message
    if msg is not None:
        try:
            await context.bot.edit_message_text(
                text, chat_id=cid, message_id=msg.message_id, reply_markup=markup, parse_mode=pm
            )
            return
        except Exception as e:
            logging.warning("edit failed: %s", e)
        try:
            await msg.delete()
        except Exception:
            pass
    await context.bot.send_message(cid, text, reply_markup=markup, parse_mode=pm)


async def show_pv2(q, context, text, markup):
    pm = None
    if text.startswith(HTML_MARK):
        text, pm = text[len(HTML_MARK):], "HTML"
    msg = q.message
    try:
        await context.bot.edit_message_text(
            text, chat_id=msg.chat_id, message_id=msg.message_id, reply_markup=markup, parse_mode=pm
        )
    except Exception as e:
        logging.warning("pv edit failed: %s", e)
        await context.bot.send_message(msg.chat_id, text, reply_markup=markup, parse_mode=pm)


def list_text(d, key):
    if key not in ("banned", "muted", "warns"):
        return _old_list_text(d, key)
    title = dict(LISTS)[key]
    html = use_html()
    now = time.time()
    if key == "banned":
        entries = [(u, "") for u in d["banned"]]
    elif key == "muted":
        entries = [(int(k), f"⏳ {fmt_dur(e - now)}" if e and e > now else "") for k, e in d["muted"].items()]
    else:
        entries = [(int(u), f"اخطار: {n}") for u, n in d["warns"].items()]
    blocks = []
    for uid, extra in entries[:30]:
        blk = user_block(d, uid, html)
        blocks.append(blk + (f"\n{extra}" if extra else ""))
    body = "\n\n".join(f"{i}. {x}" for i, x in enumerate(blocks, 1)) or "خالی است."
    if len(entries) > 30:
        body += f"\n\nو {len(entries) - 30} مورد دیگر"
    if html:
        return HTML_MARK + f"📋 {esc(title)}\n\n{body}"
    return f"📋 {title}\n\n{body}"


def scam_text():
    html = use_html()
    out = []
    for i, s in enumerate(G["scam"][-15:][::-1], 1):
        handle = f"@{s['username']}" if s["username"] else "ندارد"
        act = "بن" if s["action"] == "ban" else "سکوت"
        grp = DB.get(s["gid"], {}).get("title") or s["gid"]
        when = shop.fmt_ts(s["ts"])
        if html:
            out.append(
                f"{i}. آیدی: {esc(handle)}\nآیدی عددی: <code>{s['uid']}</code>\nنام: {esc(s['name'])}\n"
                f"گروه: {esc(grp)} | {act} | {when}\nدلیل: {esc(s['reason'])}"
            )
        else:
            out.append(
                f"{i}. آیدی: {handle}\nآیدی عددی: {s['uid']}\nنام: {s['name']}\n"
                f"گروه: {grp} | {act} | {when}\nدلیل: {s['reason']}"
            )
    head = "🚨 اسکمرهای اخیر (۱۵ مورد آخر)\n\n"
    body = "\n\n".join(out) or "هنوز موردی ثبت نشده است."
    return (HTML_MARK + head + body) if html else head + body


for _mod in list(sys.modules.values()):
    try:
        if getattr(_mod, "add_warn", None) is _old_add_warn:
            _mod.add_warn = add_warn
        if getattr(_mod, "punish", None) is _old_punish:
            _mod.punish = punish
        if getattr(_mod, "show", None) is _old_show:
            _mod.show = show
        if getattr(_mod, "list_text", None) is _old_list_text:
            _mod.list_text = list_text
    except Exception:
        pass


#END
OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
    ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
    ast.USub: operator.neg, ast.UAdd: operator.pos,
}
MONTHS = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]
WEEKDAYS = ["دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه"]


def to_jalali(gy, gm, gd):
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    jy = 979
    gy -= 1600
    gy2 = gy + 1 if gm > 2 else gy
    days = 365 * gy + (gy2 + 3) // 4 - (gy2 + 99) // 100 + (gy2 + 399) // 400 - 80 + gd + g_d_m[gm - 1]
    jy += 33 * (days // 12053)
    days %= 12053
    jy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        jy += (days - 1) // 365
        days = (days - 1) % 365
    jm = 1 + days // 31 if days < 186 else 7 + (days - 186) // 30
    jd = 1 + (days % 31 if days < 186 else (days - 186) % 30)
    return jy, jm, jd


def calc_eval(node):
    if isinstance(node, ast.Expression):
        return calc_eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in OPS:
        left, right = calc_eval(node.left), calc_eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e6):
            raise ValueError("big")
        return OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in OPS:
        return OPS[type(node.op)](calc_eval(node.operand))
    raise ValueError("bad")


async def c_date(update, context, d, cmd, rest, args):
    now = datetime.now(IR)
    jy, jm, jd = to_jalali(now.year, now.month, now.day)
    text = (
        f"📅 {WEEKDAYS[now.weekday()]} {shop.fa(jd)} {MONTHS[jm - 1]} {shop.fa(jy)}\n"
        f"🗓 {now:%Y-%m-%d}\n🕒 {shop.fa(now.strftime('%H:%M'))} (وقت ایران)"
    )
    await update.effective_message.reply_text(text)


async def c_calc(update, context, d, cmd, rest, args):
    msg = update.effective_message
    expr = rest.translate(FA_DIGITS).replace("×", "*").replace("÷", "/").replace("^", "**").replace("٫", ".").strip()
    if not expr or len(expr) > 60:
        await msg.reply_text("مثال: /calc 12*5+3")
        return
    try:
        val = calc_eval(ast.parse(expr, mode="eval"))
        if isinstance(val, float):
            val = round(val, 8)
        await msg.reply_text(f"🧮 {expr} = {val}")
    except Exception:
        await msg.reply_text("❌ عبارت نامعتبر است. مثال: /calc 12*5+3")


async def c_remind(update, context, d, cmd, rest, args):
    msg, user = update.effective_message, update.effective_user
    dur, left = split_dur(args)
    text = " ".join(left).strip()
    if not dur or not text or dur < 10 or dur > 30 * 86400:
        await msg.reply_text("مثال: /remind 30m تماس با مشتری\n(s ثانیه، m دقیقه، h ساعت، d روز)")
        return
    mine = sum(1 for r in G["reminders"] if r["uid"] == user.id)
    if mine >= 10:
        await msg.reply_text("حداکثر ۱۰ یادآوری فعال دارید.")
        return
    G["reminders"].append({
        "chat": msg.chat_id, "uid": user.id, "ts": time.time() + dur,
        "text": text[:500], "name": mention(user),
    })
    save()
    await msg.reply_text(f"⏰ یادآوری ثبت شد؛ {fmt_dur(dur)} دیگر.")


def account_text(uid):
    s = shop.get_sub(uid)
    pays = [p for p in G["payments"] if p.get("uid") == uid and p.get("stars")]
    if s:
        left = max(0, int((s["exp"] - time.time()) // 86400))
        head = f"✅ اشتراک فعال\nانقضا: {shop.fmt_ts(s['exp'])}\nباقی‌مانده: {shop.fa(left)} روز\nگروه‌ها: {len(s['groups'])}"
    else:
        head = "اشتراک فعالی ندارید."
    hist = "\n".join(f"▸ {shop.fmt_ts(p['ts'])} — {p['days']} روز — {p['stars']} ⭐" for p in pays[-5:]) or "▸ ندارد"
    return f"👤 حساب من\n🆔 {uid}\n\n{head}\n\nآخرین پرداخت‌ها:\n{hist}"


def status_text():
    now = time.time()
    subs = G["subs"]
    active = sum(1 for s in subs.values() if s["exp"] > now)
    soon = sum(1 for s in subs.values() if 0 < s["exp"] - now < 3 * 86400)
    last = max((p["ts"] for p in G["payments"] if p.get("stars")), default=0)
    return (
        f"🟢 ربات زنده است\n⏱ آپتایم: {fmt_dur(now - START_TIME)}\n"
        f"👥 گروه‌ها: {len(groups())} (مجاز: {len(G['allow'])})\n"
        f"💎 اشتراک فعال: {active} | منقضی در ۳ روز آینده: {soon}\n"
        f"💰 آخرین پرداخت: {shop.fmt_ts(last) if last else 'ندارد'}\n"
        f"⚠️ خطاهای ثبت‌شده: {ERR['count']}\n💾 آخرین بک‌آپ: {G['last_backup'] or 'هنوز نه'}"
    )


def report_text():
    now = time.time()
    good = [p for p in G["payments"] if p.get("stars") and not p.get("flag")]

    def agg(since):
        ps = [p for p in good if p["ts"] >= since]
        return len(ps), sum(p["stars"] for p in ps)

    n1, s1 = agg(now - 86400)
    n7, s7 = agg(now - 7 * 86400)
    n30, s30 = agg(now - 30 * 86400)
    na, sa = agg(0)
    by = {}
    for p in good:
        by[p["days"]] = by.get(p["days"], 0) + 1
    top = max(by.items(), key=lambda x: x[1]) if by else None
    buyers = {}
    for p in good:
        buyers[p["uid"]] = buyers.get(p["uid"], 0) + 1
    repeat = sum(1 for v in buyers.values() if v > 1)
    active = sum(1 for s in G["subs"].values() if s["exp"] > now)
    return (
        "📈 گزارش فروش\n\n"
        f"۲۴ ساعت: {n1} خرید — {s1} ⭐\nهفته: {n7} خرید — {s7} ⭐\nماه: {n30} خرید — {s30} ⭐\n"
        f"کل: {na} خرید — {sa} ⭐\n\n"
        f"خریدارها: {len(buyers)} (تمدیدکننده: {repeat})\nاشتراک فعال: {active}\n"
        f"تست رایگان گرفته‌شده: {len(G.get('trials', []))}\n"
        f"پرطرفدارترین پلن: {str(top[0]) + ' روزه (' + str(top[1]) + ' خرید)' if top else 'ندارد'}"
    )


async def send_db_backup(bot, note="🌙 بک‌آپ خودکار"):
    try:
        save()
        with open(m.DATA_FILE, "rb") as f:
            data = f.read()
        bio = io.BytesIO(data)
        day = datetime.now(IR).strftime("%Y-%m-%d")
        await bot.send_document(
            OWNER_ID, bio, filename=f"data2-{day}.json",
            caption=f"{note}\n{len(data) // 1024} KB | گروه‌ها: {len(groups())} | اشتراک فعال: "
                    f"{sum(1 for s in G['subs'].values() if s['exp'] > time.time())}",
        )
        return True
    except Exception as e:
        logging.warning("backup failed: %s", e)
        try:
            await bot.send_message(OWNER_ID, f"⚠️ ارسال فایل بک‌آپ ممکن نشد: {str(e)[:200]}")
        except Exception:
            pass
        return False


async def owner_pv(update, context, cmd, rest, args):
    msg = update.effective_message
    if cmd == "status":
        await msg.reply_text(status_text())
    elif cmd == "backupnow":
        ok = await send_db_backup(context.bot, "💾 بک‌آپ دستی")
        if ok:
            G["last_backup"] = shop.fmt_ts(time.time())
            save()
    elif cmd == "setfaq":
        if not rest.strip():
            await msg.reply_text("مثال: /setfaq متن سوالات متداول")
        else:
            G["faq"] = rest.strip()
            save()
            await msg.reply_text("✅ ثبت شد.")
    elif cmd == "testcopy":
        await send_rich(
            context.bot, msg.chat_id,
            "تست کپی:\nآیدی عددی: <code>123456789</code>\nاگر با لمس عدد کپی شد، همه‌چیز درست است. "
            "اگر تگ‌ها را می‌بینید: /copymode plain",
            "تست کپی (حالت ساده):\nآیدی عددی: 123456789",
        )
    elif cmd == "copymode":
        a = args[0].lower() if args else ""
        if a in ("html", "plain"):
            G["copy_mode"] = a
            save()
            await msg.reply_text(f"✅ حالت نمایش آیدی: {a}")
        else:
            await msg.reply_text(f"حالت فعلی: {G.get('copy_mode')}\n/copymode html | plain")
    else:
        return False
    return True


PV_USER_CMDS = {"date": c_date, "calc": c_calc, "remind": c_remind}


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and not context.user_data.get("await"):
        text = msg.text.strip()
        if user.id == OWNER_ID and msg.reply_to_message is not None:
            uid = G["support"].get(str(msg.reply_to_message.message_id))
            if uid:
                try:
                    await context.bot.send_message(uid, f"📞 پاسخ پشتیبانی:\n\n{msg.text}")
                    await msg.reply_text("✅ ارسال شد.")
                except Exception as e:
                    await msg.reply_text(f"❌ ارسال نشد: {e}")
                return
        cmd, rest = m.parse_cmd(text)
        args = rest.split()
        if cmd in PV_USER_CMDS:
            await PV_USER_CMDS[cmd](update, context, None, cmd, rest, args)
            return
        if cmd == "me":
            await msg.reply_text(account_text(user.id))
            return
        if user.id == OWNER_ID and cmd and await owner_pv(update, context, cmd, rest, args):
            return
    await _old_handle_pv(update, context)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    st = context.user_data.get("await")
    if st and st.get("step") == "support" and msg is not None and msg.text:
        text = msg.text.strip()
        context.user_data.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        if text.startswith("/"):
            return False
        info = (
            f"📨 پیام پشتیبانی\n\n🆔 آیدی عددی: {user.id}\n"
            f"یوزرنیم: {'@' + user.username if user.username else 'ندارد'}\nنام: {user.full_name}\n\n{text}\n\n"
            "(برای پاسخ، روی همین پیام ریپلای کنید)"
        )
        try:
            sent = await context.bot.send_message(OWNER_ID, info)
            G["support"][str(sent.message_id)] = user.id
            if len(G["support"]) > 300:
                for k in list(G["support"])[:50]:
                    G["support"].pop(k, None)
            save()
            await msg.reply_text("✅ پیام شما برای پشتیبانی ارسال شد؛ پاسخ را همین‌جا دریافت می‌کنید.")
        except Exception:
            await msg.reply_text("❌ ارسال نشد. کمی بعد دوباره تلاش کنید.")
        return True
    return await _old_pv_state(update, context)


def menu(uid):
    text, kb = _old_menu(uid)
    rows = [list(r) for r in kb.inline_keyboard]
    rows.append([b("📞 پشتیبانی", "m:sup"), b("❓ سوالات متداول", "m:faq")])
    if shop.get_sub(uid):
        rows.append([b("👤 حساب من", "m:me")])
    return text, Markup(rows)


async def on_shop(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if act == "sup":
        await safe_answer(q)
        context.user_data["await"] = {"step": "support"}
        await context.bot.send_message(q.message.chat_id, "📞 پیام خود را برای پشتیبانی بنویسید و بفرستید.\n(برای لغو: /cancel)")
    elif act == "faq":
        await safe_answer(q)
        await show_pv(q, context, G["faq"], Markup([[b("◄ بازگشت", "m:menu")]]))
    elif act == "me":
        await safe_answer(q)
        await show_pv(q, context, account_text(q.from_user.id), Markup([[b("◄ بازگشت", "m:menu")]]))
    else:
        await _old_on_shop(update, context)


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(2, [b("📈 گزارش فروش", "o:rp"), b("🩺 وضعیت ربات", "o:st")])
    rows.insert(3, [b("🚨 اسکمرها", "o:sc")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID or (q.data or "") not in ("o:rp", "o:st", "o:sc"):
        return await _old_on_owner(update, context)
    await safe_answer(q)
    text = {"o:rp": report_text, "o:st": status_text, "o:sc": scam_text}[q.data]()
    await show_pv2(q, context, text, Markup([[b("🔄 تازه‌سازی", q.data)], [b("◄ بازگشت", "o:main")]]))


async def on_error(update, context):
    ERR["count"] += 1
    await _old_on_error(update, context)
    now = time.time()
    if now - ERR["last"] > 600:
        ERR["last"] = now
        try:
            await context.bot.send_message(
                OWNER_ID, f"⚠️ خطا در ربات:\n{type(context.error).__name__}: {str(context.error)[:300]}"
            )
        except Exception:
            pass


async def batch_loop(app):
    while True:
        await asyncio.sleep(20)
        try:
            now = time.time()
            ir = datetime.now(IR)
            hm, day = ir.strftime("%H:%M"), ir.strftime("%Y-%m-%d")
            if hm == BACKUP_AT and G.get("last_backup_day") != day:
                G["last_backup_day"] = day
                if await send_db_backup(app.bot):
                    G["last_backup"] = shop.fmt_ts(now)
                save()
            due = [r for r in G["reminders"] if r["ts"] <= now]
            if due:
                G["reminders"] = [r for r in G["reminders"] if r["ts"] > now]
                save()
                for r in due:
                    try:
                        await app.bot.send_message(r["chat"], f"⏰ یادآوری برای {r['name']}:\n{r['text']}")
                    except Exception as e:
                        logging.warning("remind failed: %s", e)
        except Exception as e:
            logging.warning("batch loop: %s", e)


async def post_init(app):
    await _old_post_init(app)
    spawn(batch_loop(app))


for _mod in (m, owner2, btnfix, panel, fixes):
    _mod.owner_kb = owner_kb
m.handle_pv = handle_pv
m.pv_state = pv_state
m.on_owner = on_owner
m.on_error = on_error
m.post_init = post_init
shop.menu = menu
shop.on_shop = on_shop
m.COMMANDS["date"] = (c_date, 0)
m.COMMANDS["calc"] = (c_calc, 0)
m.COMMANDS["remind"] = (c_remind, 0)
m.ALIASES["تاریخ"] = "date"
m.EXACT_ONLY.add("تاریخ")

if __name__ == "__main__":
    m.main()


#END
