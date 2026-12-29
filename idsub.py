import asyncio
import csv
import io
import re
import sys
import idfinder
import walletfix
import restore
import batch1
import batch2
import shop
import main as m
from main import *
from telegram import LabeledPrice
from batch1 import esc, send_rich, show_pv2

IR = timezone(timedelta(minutes=210))
LIMIT_STEPS = [0, 5, 10, 20, 50, 100, 200]
DEFAULT_INTRO = (
    "🔎 پیدا کردن آیدی عددی\n\n"
    "با اشتراک، یوزرنیم یا آیدی هر کاربر را بفرستید تا آیدی عددی و مشخصاتش را بگیرید.\n"
    "فوروارد پیام و ارسال کارت مخاطب هم کار می‌کند.\n\n"
    "ℹ️ فقط کاربرانی پیدا می‌شوند که ربات آن‌ها را دیده باشد."
)
fa, stars_label, fmt_ts = shop.fa, shop.stars_label, shop.fmt_ts
BOT_LINK = shop.BOT_LINK

_old_menu = shop.menu
_old_on_shop = shop.on_shop
_old_pre = shop.pre_checkout
_old_paid = shop.on_paid
_old_handle_pv = m.handle_pv
_old_pv_state = m.pv_state
_old_on_owner = m.on_owner
_old_owner_kb = m.owner_kb
_old_post_init = m.post_init
_old_ensure = restore.ensure_g
_old_since = walletfix.since_last
_old_wallet_text = walletfix.wallet_text


def P():
    d = G.setdefault("idp", {})
    d.setdefault("plans", [{"days": 7, "stars": 500}, {"days": 30, "stars": 1500}])
    d.setdefault("subs", {})
    d.setdefault("payments", [])
    d.setdefault("trials", [])
    d.setdefault("codes", {})
    d.setdefault("user_codes", {})
    d.setdefault("pending_price", {})
    d.setdefault("usage", {})
    d.setdefault("hidden", [])
    d.setdefault("festival", None)
    d.setdefault("daily_limit", 20)
    d.setdefault("enabled", True)
    d.setdefault("welcome", "")
    return d


def today():
    return datetime.now(IR).strftime("%Y-%m-%d")


def find_plan(days):
    return next((x for x in P()["plans"] if x["days"] == days), None)


def plan_label(x):
    if x["stars"] == 0:
        return f"🎁 تست رایگان — {fa(x['days'])} روز"
    return f"{fa(x['days'])} روز — {stars_label(x['stars'])}"


def id_sub(uid):
    s = P()["subs"].get(str(uid))
    return s if s and s["exp"] > time.time() else None


def fest_pct():
    f = P()["festival"]
    return f["percent"] if f and f["until"] > time.time() else 0


def user_code(uid):
    p = P()
    code = p["user_codes"].get(str(uid))
    info = p["codes"].get(code) if code else None
    if batch2.valid_code(info, uid, "discount"):
        return code, info
    p["user_codes"].pop(str(uid), None)
    return None, None


def price_for(uid, days):
    plan = find_plan(days)
    if not plan:
        return None, 0, None
    pct = fest_pct()
    code, info = user_code(uid)
    if info:
        pct = max(pct, info["percent"])
    base = plan["stars"]
    price = base if base == 0 else max(1, round(base * (100 - pct) / 100))
    return price, pct, code


def activate_id(uid, days, stars, charge):
    p, now = P(), time.time()
    s = p["subs"].get(str(uid))
    if s and s["exp"] > now:
        s["exp"] += days * 86400
    else:
        s = {"exp": now + days * 86400}
        p["subs"][str(uid)] = s
    s["n3"] = s["notified"] = s["expired"] = False
    p["payments"].append({"uid": uid, "days": days, "stars": stars, "charge": charge, "ts": now})
    save()
    return s


def usage_today(uid):
    u = P()["usage"].get(str(uid))
    return u["n"] if u and u["day"] == today() else 0


def check_quota(uid):
    if uid == OWNER_ID:
        return True, None
    if not id_sub(uid):
        return False, "nosub"
    p = P()
    u = p["usage"].setdefault(str(uid), {"day": today(), "n": 0})
    if u["day"] != today():
        u["day"], u["n"] = today(), 0
    if p["daily_limit"] and u["n"] >= p["daily_limit"]:
        return False, "limit"
    u["n"] += 1
    return True, None


async def notify_id(context, title, uid, extra=""):
    info = G.get("people", {}).get(str(uid), {})
    h = f"{title}\n\n{idfinder.block(uid, info.get('name'), info.get('username'), True)}"
    pl = f"{title}\n\n{idfinder.block(uid, info.get('name'), info.get('username'), False)}"
    if extra:
        h += "\n" + esc(extra)
        pl += "\n" + extra
    await send_rich(context.bot, OWNER_ID, h, pl)


def id_status_text(uid):
    s, p = id_sub(uid), P()
    left = max(0, int((s["exp"] - time.time()) // 86400))
    limit = p["daily_limit"]
    return (
        "🔎 پیدا کردن آیدی عددی\n\n✅ اشتراک فعال\n"
        f"انقضا: {fmt_ts(s['exp'])}\nباقی‌مانده: {fa(left)} روز\n"
        f"جستجوی امروز: {fa(usage_today(uid))} از {fa(limit) if limit else 'نامحدود'}\n\n"
        "روش استفاده:\n• @username یا آیدی عددی را بفرستید\n• پیام کاربر را برای ربات فوروارد کنید\n"
        "• کارت مخاطب را بفرستید\n• /idlink ← لینک ثبت آیدی (برای کسی که ربات او را نمی‌شناسد)\n"
        "• /hideid ← پنهان کردن آیدی خودتان از جستجوها"
    )


def id_page(uid):
    p = P()
    if not p["enabled"]:
        return "🔎 این محصول فعلاً در دسترس نیست.", Markup([[b("◄ بازگشت", "m:menu")]])
    if id_sub(uid):
        rows = [[b("🔄 تمدید اشتراک", "m:idp")], [b("🎟 کد تخفیف / هدیه", "m:idcode")], [b("◄ بازگشت", "m:menu")]]
        return id_status_text(uid), Markup(rows)
    text = p["welcome"] or DEFAULT_INTRO
    pct = fest_pct()
    if pct:
        text += f"\n\n🎉 جشنواره: {fa(pct)}٪ تخفیف"
    rows = [[b("🛒 تهیه اشتراک", "m:idp")], [b("🎟 کد تخفیف / هدیه", "m:idcode")], [b("◄ بازگشت", "m:menu")]]
    return text, Markup(rows)


def plans_text(uid):
    text = "💎 نرخ اشتراک پیدا کردن آیدی\n\n"
    f = P()["festival"]
    if f and f["until"] > time.time():
        text += f"🎉 جشنواره: {fa(f['percent'])}٪ تخفیف تا {fmt_ts(f['until'])}\n"
    code, info = user_code(uid)
    if info:
        text += f"🎟 کد تخفیف {code} اعمال شده ({fa(info['percent'])}٪)\n"
    return text + "\nپلن موردنظر خود را انتخاب کنید:"


def plans_kb(uid):
    rows = []
    for x in P()["plans"]:
        price, pct, _ = price_for(uid, x["days"])
        if x["stars"] and pct:
            lab = f"{fa(x['days'])} روز — {stars_label(price)} 🔥 ({fa(pct)}٪ تخفیف)"
        else:
            lab = plan_label(x)
        rows.append([b(lab, f"m:idbuy:{x['days']}")])
    rows.append([b("🎟 کد تخفیف / هدیه", "m:idcode")])
    rows.append([b("◄ بازگشت", "m:id")])
    return Markup(rows)


def menu(uid):
    p = P()
    gm = shop.get_sub(uid)
    lines = [
        "سلام خدمت شما 🌹", "",
        "این ربات خصوصی است. برای تهیه اشتراک یکی از محصولات زیر را انتخاب کنید:", "",
        "🛡 مدیریت گروه — " + (f"✅ فعال تا {fmt_ts(gm['exp'])}" if gm else "بدون اشتراک"),
    ]
    rows = [[b("🛡 اشتراک مدیریت گروه", "m:gm")]]
    if p["enabled"]:
        idm = id_sub(uid)
        lines.append("🔎 پیدا کردن آیدی عددی — " + (f"✅ فعال تا {fmt_ts(idm['exp'])}" if idm else "بدون اشتراک"))
        rows.append([b("🔎 اشتراک پیدا کردن آیدی", "m:id")])
    rows.append([b("📞 پشتیبانی", "m:sup"), b("❓ سوالات متداول", "m:faq")])
    return "\n".join(lines), Markup(rows)


async def send_id_invoice(context, chat_id, uid, days):
    price, pct, code = price_for(uid, days)
    if price is None:
        return
    P()["pending_price"][str(uid)] = {"days": days, "price": price, "code": code, "ts": time.time()}
    save()
    extra = {}
    if shop.INVOICE_PHOTO:
        extra = {"photo_url": shop.INVOICE_PHOTO, "photo_width": 512, "photo_height": 512}
    desc = f"دسترسی به جستجوی آیدی عددی به مدت {fa(days)} روز"
    if pct:
        desc += f"\n🔥 {fa(pct)}٪ تخفیف اعمال شد"
    try:
        await context.bot.send_invoice(
            chat_id, f"اشتراک پیدا کردن آیدی {fa(days)} روزه", desc, f"idsub:{uid}:{days}",
            currency="XTR", prices=[LabeledPrice(f"اشتراک {fa(days)} روزه", price)], **extra,
        )
    except Exception as e:
        logging.warning("id invoice failed: %s", e)
        await context.bot.send_message(chat_id, "⚠️ ارسال فاکتور پرداخت ممکن نشد. کمی بعد دوباره تلاش کنید.")
        await notify_id(context, "⚠️ ارسال فاکتور آیدی ناموفق بود", uid, str(e)[:150])


async def pre_checkout(update, context):
    q = update.pre_checkout_query
    payload = q.invoice_payload or ""
    if not payload.startswith("idsub:"):
        return await _old_pre(update, context)
    ok = q.currency == "XTR" and P()["enabled"]
    try:
        parts = payload.split(":")
        uid, days = int(parts[1]), int(parts[2])
        allowed = set()
        plan = find_plan(days)
        if plan and plan["stars"]:
            allowed.add(plan["stars"])
        pend = P()["pending_price"].get(str(uid))
        if pend and pend["days"] == days and time.time() - pend["ts"] < 7200:
            allowed.add(pend["price"])
        ok = ok and uid == q.from_user.id and q.total_amount in allowed
    except Exception:
        ok = False
    await q.answer(ok=ok, error_message=None if ok else "پرداخت نامعتبر است.")


async def on_paid(update, context):
    msg, user = update.effective_message, update.effective_user
    sp = msg.successful_payment
    payload = (sp.invoice_payload or "") if sp else ""
    if not payload.startswith("idsub:"):
        return await _old_paid(update, context)
    p = P()
    charge = sp.telegram_payment_charge_id
    if any(x.get("charge") == charge for x in p["payments"]):
        return
    idfinder.put_person(user.id, user.full_name, user.username)
    try:
        parts = payload.split(":")
        payer, days = int(parts[1]), int(parts[2])
    except Exception:
        await notify_id(context, "⚠️ پرداخت نامعتبر (آیدی)", user.id, f"{payload} ({sp.total_amount} {sp.currency})")
        return
    plan = find_plan(days)
    pend = p["pending_price"].get(str(user.id))
    allowed = set()
    if plan and plan["stars"]:
        allowed.add(plan["stars"])
    if pend and pend["days"] == days:
        allowed.add(pend["price"])
    if payer != user.id or sp.currency != "XTR" or sp.total_amount not in allowed:
        p["payments"].append({"uid": user.id, "days": 0, "stars": sp.total_amount, "charge": charge, "ts": time.time(), "flag": True})
        save()
        await notify_id(context, "⚠️ پرداخت آیدی نیازمند بررسی", user.id, f"{payload} ({sp.total_amount} {sp.currency})")
        await msg.reply_text("پرداخت شما ثبت شد ولی نیاز به بررسی دارد؛ به‌زودی پیگیری می‌شود.")
        return
    activate_id(user.id, days, sp.total_amount, charge)
    if pend and pend.get("code"):
        info = p["codes"].get(pend["code"])
        if info and user.id not in info["used"]:
            info["used"].append(user.id)
        p["user_codes"].pop(str(user.id), None)
    p["pending_price"].pop(str(user.id), None)
    save()
    await msg.reply_text("✅ پرداخت با موفقیت انجام شد!\n\n" + id_status_text(user.id),
                         reply_markup=Markup([[b("🔄 تمدید اشتراک", "m:idp")]]))
    await notify_id(context, "💰 خرید جدید (اشتراک آیدی)", user.id, f"پلن: {days} روز | مبلغ: {sp.total_amount} ⭐")


async def give_trial(context, chat_id, user, plan):
    p = P()
    if str(user.id) in p["subs"] or user.id in p["trials"]:
        await context.bot.send_message(chat_id, "⛔ شما قبلاً از اشتراک یا تست رایگان این محصول استفاده کرده‌اید.")
        return
    p["trials"].append(user.id)
    activate_id(user.id, plan["days"], 0, f"idtrial:{user.id}")
    await context.bot.send_message(
        chat_id, f"🎁 تست رایگان {fa(plan['days'])} روزه فعال شد!\n\n{id_status_text(user.id)}",
        reply_markup=Markup([[b("◄ بازگشت", "m:id")]]),
    )
    await notify_id(context, "🎁 تست رایگان آیدی فعال شد", user.id, f"مدت: {plan['days']} روز")


async def on_shop(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if act not in ("gm", "id", "idp", "idbuy", "idcode"):
        return await _old_on_shop(update, context)
    await safe_answer(q)
    user, chat_id = q.from_user, q.message.chat_id
    idfinder.put_person(user.id, user.full_name, user.username)
    if act == "gm":
        text, kb = _old_menu(user.id)
        rows = [list(r) for r in kb.inline_keyboard]
        rows.append([b("◄ محصولات", "m:menu")])
        await show_pv(q, context, text, Markup(rows))
    elif act == "id":
        text, kb = id_page(user.id)
        await show_pv(q, context, text, kb)
    elif not P()["enabled"]:
        await show_pv(q, context, "🔎 این محصول فعلاً در دسترس نیست.", Markup([[b("◄ بازگشت", "m:menu")]]))
    elif act == "idp":
        await show_pv(q, context, plans_text(user.id), plans_kb(user.id))
    elif act == "idbuy":
        days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        plan = find_plan(days)
        if plan is None:
            await context.bot.send_message(chat_id, "این پلن دیگر موجود نیست.")
        elif plan["stars"] == 0:
            await give_trial(context, chat_id, user, plan)
        else:
            await send_id_invoice(context, chat_id, user.id, days)
    elif act == "idcode":
        context.user_data["await"] = {"step": "idcode_in"}
        await context.bot.send_message(chat_id, "🎟 کد تخفیف یا کد هدیه‌ی «پیدا کردن آیدی» را بفرستید.\n(برای لغو: /cancel)")


def format_results(results, html):
    return "\n\n".join(idfinder.block(r["id"], r["name"], r["username"], html) for r in results[:5])


async def prompt_sub(context, chat_id, why):
    if why == "limit":
        await context.bot.send_message(chat_id, f"⛔ سقف جستجوی امروز ({P()['daily_limit']}) تمام شد. فردا دوباره امتحان کنید.")
    else:
        await context.bot.send_message(chat_id, "🔒 برای پیدا کردن آیدی عددی اشتراک لازم است.",
                                       reply_markup=Markup([[b("🔎 تهیه اشتراک", "m:id")]]))


async def user_search(update, context, query):
    msg, user = update.effective_message, update.effective_user
    ok, why = check_quota(user.id)
    if not ok:
        await prompt_sub(context, msg.chat_id, why)
        return
    q = idfinder.norm_query(query)
    if not q:
        await msg.reply_text("یوزرنیم یا آیدی عددی را بفرستید. مثال: @renjr")
        return
    hidden = P()["hidden"]
    results = [r for r in await idfinder.lookup(context, q) if int(r["id"]) not in hidden]
    save()
    if not results:
        await msg.reply_text(
            f"🔎 «{q}» پیدا نشد.\n\nربات فقط کاربرانی را می‌شناسد که قبلاً دیده است. پیام او را فوروارد کنید، "
            "کارت مخاطبش را بفرستید، یا /idlink را بزنید و لینک ثبت آیدی را برایش بفرستید."
        )
        return
    await send_rich(context.bot, msg.chat_id, "🔎 نتیجه‌ی جستجو\n\n" + format_results(results, True),
                    "🔎 نتیجه‌ی جستجو\n\n" + format_results(results, False))


def extract(msg):
    found, notes = [], []
    fo = getattr(msg, "forward_origin", None)
    if fo is not None:
        su = getattr(fo, "sender_user", None)
        if su is not None and not su.is_bot:
            found.append((su.id, su.full_name, su.username))
        elif getattr(fo, "sender_user_name", None):
            notes.append("فرستنده‌ی این پیام آیدی‌اش را پنهان کرده است (تنظیمات حریم خصوصی).")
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
    return found, notes


async def on_user_msg(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is None or user is None or user.id == OWNER_ID or user.is_bot:
        return
    found, notes = extract(msg)
    if not found and not notes:
        return
    ok, why = check_quota(user.id)
    if not ok:
        await prompt_sub(context, msg.chat_id, why)
        return
    hidden = P()["hidden"]
    found = [x for x in found if x[0] not in hidden]
    for uid, name, un in found:
        idfinder.put_person(uid, name, un)
    if found:
        save()
        h = "\n\n".join(idfinder.block(u, n, un, True) for u, n, un in found)
        pl = "\n\n".join(idfinder.block(u, n, un, False) for u, n, un in found)
        await send_rich(context.bot, msg.chat_id, "🔎 آیدی پیدا شد\n\n" + h, "🔎 آیدی پیدا شد\n\n" + pl)
    if notes:
        await msg.reply_text("\n".join(notes))


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and not context.user_data.get("await"):
        text = msg.text.strip()
        cmd, rest = m.parse_cmd(text)
        args = rest.split()
        if user.id == OWNER_ID:
            if cmd in ("idgrant", "idreset"):
                if not args:
                    await msg.reply_text("مثال: /idgrant 123456789 30  یا  /idreset 123456789")
                    return
                uid = int(args[0]) if args[0].isdigit() else None
                if uid is None:
                    res = idfinder.finder.search(args[0].lstrip("@").lower())
                    uid = res[0][0] if res else None
                if uid is None:
                    await msg.reply_text("کاربر پیدا نشد. آیدی عددی را بفرستید.")
                    return
                if cmd == "idgrant":
                    days = int(args[1]) if len(args) > 1 and args[1].isdigit() else 0
                    if not days:
                        await msg.reply_text("مثال: /idgrant 123456789 30")
                        return
                    s = activate_id(uid, days, 0, "grant")
                    await msg.reply_text(f"✅ اشتراک آیدی تا {fmt_ts(s['exp'])} فعال شد.")
                    try:
                        await context.bot.send_message(uid, "✅ اشتراک پیدا کردن آیدی شما فعال شد.",
                                                       reply_markup=Markup([[b("🔎 باز کردن", "m:id")]]))
                    except Exception:
                        pass
                else:
                    await reset_id_user(context, uid)
                    await msg.reply_text(f"✅ اشتراک آیدی کاربر {uid} صفر شد.")
                return
        else:
            mt = idfinder.FIND_RE.match(text) or idfinder.BARE_RE.match(text)
            if mt:
                idfinder.put_person(user.id, user.full_name, user.username)
                await user_search(update, context, mt.group(1))
                return
            p = P()
            if cmd == "idlink":
                if id_sub(user.id):
                    await msg.reply_text(
                        f"🔗 لینک ثبت آیدی:\n{BOT_LINK}?start=id\n\nاین لینک را برای کسی بفرستید؛ وقتی باز کند و Start بزند، "
                        "آیدی‌اش ثبت می‌شود و می‌توانید جستجویش کنید."
                    )
                else:
                    await prompt_sub(context, msg.chat_id, "nosub")
                return
            if cmd == "hideid":
                if user.id not in p["hidden"]:
                    p["hidden"].append(user.id)
                    save()
                await msg.reply_text("✅ آیدی شما از نتیجه‌ی جستجوها پنهان شد. برای برگرداندن: /showid")
                return
            if cmd == "showid":
                if user.id in p["hidden"]:
                    p["hidden"].remove(user.id)
                    save()
                await msg.reply_text("✅ آیدی شما دوباره در جستجوها دیده می‌شود.")
                return
    await _old_handle_pv(update, context)


async def id_watcher(app):
    while True:
        await asyncio.sleep(60)
        try:
            now, p = time.time(), P()
            renew = Markup([[b("🔄 تمدید اشتراک آیدی", "m:idp")]])
            for uid, s in list(p["subs"].items()):
                left = s["exp"] - now
                if left > 0:
                    if left < 3 * 86400 and not s.get("n3"):
                        s["n3"] = True
                        save()
                        try:
                            await app.bot.send_message(int(uid), "⏰ اشتراک پیدا کردن آیدی شما کمتر از ۳ روز دیگر تمام می‌شود.", reply_markup=renew)
                        except Exception:
                                   except Exception:
                            pass
                    if left < 86400 and not s.get("notified"):
                        s["notified"] = True
                        save()
                        try:
                            await app.bot.send_message(int(uid), "⏰ اشتراک پیدا کردن آیدی شما کمتر از ۲۴ ساعت دیگر تمام می‌شود.", reply_markup=renew)
                        except Exception:
                            pass
                elif not s.get("expired"):
                    s["expired"] = True
                    save()
                    try:
                        await app.bot.send_message(int(uid), "⛔ اشتراک پیدا کردن آیدی شما تمام شد.", reply_markup=renew)
                    except Exception:
                        pass
        except Exception as e:
            logging.warning("id watcher: %s", e)


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(MessageHandler(filters.ChatType.PRIVATE, on_user_msg), group=5)
    spawn(id_watcher(app))


def ensure_g():
    _old_ensure()
    P()


def since_last():
    done = [w for w in G["withdrawals"] if w["ok"]]
    t0 = done[-1]["ts"] if done else 0
    extra = sum(x["stars"] for x in P()["payments"] if x.get("stars") and not x.get("flag") and x["ts"] > t0)
    return _old_since() + extra


async def wallet_text(bot):
    text = await _old_wallet_text(bot)
    got = sum(x["stars"] for x in P()["payments"] if x.get("stars") and not x.get("flag"))
    return text.replace("\n\n⚠️", f"\nاز اشتراک آیدی (ثبت‌شده): {got} ⭐\n\n⚠️", 1)


#END
def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    idx = next((i for i, r in enumerate(rows) if any(x.callback_data == "o:sh" for x in r)), None)
    rows.insert(idx + 1 if idx is not None else 2, [b("🔎 فروش اشتراک آیدی", "o:iq")])
    return Markup(rows)


def iq_text():
    p, now = P(), time.time()
    active = sum(1 for s in p["subs"].values() if s["exp"] > now)
    f = p["festival"]
    fest = f"{f['percent']}٪ تا {fmt_ts(f['until'])}" if f and f["until"] > now else "خاموش"
    return (
        "🔎 فروش اشتراک پیدا کردن آیدی\n\n"
        f"وضعیت فروش: {'🟢 باز' if p['enabled'] else '🔴 بسته'}\n"
        f"پلن‌ها: {len(p['plans'])} | اشتراک فعال: {active}\nجشنواره: {fest}\nکدها: {len(p['codes'])}\n"
        f"سقف جستجوی روزانه‌ی هر کاربر: {p['daily_limit'] or 'نامحدود'}\n"
        f"کاربران شناخته‌شده در پایگاه: {len(G.get('people', {}))}"
    )


def iq_kb():
    p = P()
    return Markup([
        [b("💰 پلن‌ها و قیمت‌ها", "o:iqp"), b("👥 مشترک‌ها", "o:iqs")],
        [b("🎟 کدهای هدیه و تخفیف", "o:iqc"), b("🎉 جشنواره", "o:iqf")],
        [b("📈 گزارش فروش", "o:iqr"), b("🧾 پرداخت‌ها", "o:iqy")],
        [b("📢 پیام هدفمند", "o:iqt"), b("📤 خروجی مشتری‌ها", "o:iqex")],
        [b("➖", "o:iql:-"), b(f"سقف جستجو در روز: {p['daily_limit'] or '∞'}", "o:iql:="), b("➕", "o:iql:+")],
        [b("✉️ متن معرفی", "o:iqw"), b("🟢 فروش باز" if p["enabled"] else "🔴 فروش بسته", "o:iqen")],
        [b("◄ بازگشت", "o:main")],
    ])


def plans_owner_text():
    body = "\n".join(f"{i}. {plan_label(x)}" for i, x in enumerate(P()["plans"], 1)) or "پلنی وجود ندارد."
    return f"💰 پلن‌ها و قیمت‌های اشتراک آیدی\n\nمشتری‌ها همین پلن‌ها را می‌بینند.\n\n{body}"


def plans_owner_kb():
    rows = [[b(plan_label(x), f"o:iqpi:{x['days']}")] for x in P()["plans"]]
    rows.append([b("➕ افزودن پلن", "o:iqpa"), b("🎁 افزودن تست رایگان", "o:iqpt")])
    rows.append([b("◄ بازگشت", "o:iq")])
    return Markup(rows)


def sub_detail(uid):
    s = P()["subs"].get(uid)
    if not s:
        return None
    info = G.get("people", {}).get(uid, {})
    state = "✅ فعال" if s["exp"] > time.time() else "⌛ منقضی"
    tail = f"\nوضعیت: {state}\nانقضا: {fmt_ts(s['exp'])}\nجستجوی امروز: {usage_today(uid)}"
    h = idfinder.block(int(uid), info.get("name"), info.get("username"), True) + tail
    pl = idfinder.block(int(uid), info.get("name"), info.get("username"), False) + tail
    return batch2.rich(h, pl)


async def reset_id_user(context, uid):
    p = P()
    had = p["subs"].pop(str(uid), None) is not None
    if uid in p["trials"]:
        p["trials"].remove(uid)
    for c in p["codes"].values():
        if uid in c["used"]:
            c["used"].remove(uid)
    p["user_codes"].pop(str(uid), None)
    p["pending_price"].pop(str(uid), None)
    save()
    try:
        await context.bot.send_message(
            uid, "♻️ اشتراک پیدا کردن آیدی شما صفر شد؛ می‌توانید دوباره اقدام کنید.",
            reply_markup=Markup([[b("🔎 تهیه اشتراک", "m:id")]]),
        )
    except Exception:
        pass
    return had


def make_gift(text):
    t_ = text.translate(FA_DIGITS).split()
    if len(t_) < 2 or not t_[0].isdigit() or not t_[1].isdigit():
        return None
    days, people = int(t_[0]), int(t_[1])
    if not 1 <= days <= 365 or not 1 <= people <= 100000:
        return None
    codes = P()["codes"]
    code = None
    if len(t_) > 2:
        code = t_[2].upper()
        if not re.fullmatch(r"[A-Z0-9_\-]{3,20}", code) or code in codes:
            return None
    while code is None:
        cand = "IDGIFT-" + secrets.token_hex(3).upper()
        if cand not in codes:
            code = cand
    codes[code] = {"type": "gift", "days": days, "max": people, "used": [], "exp": 0}
    save()
    return code


def make_disc(text):
    t_ = text.translate(FA_DIGITS).split()
    if len(t_) < 2 or not t_[1].isdigit():
        return None
    code, pct = t_[0].upper(), int(t_[1])
    mx = int(t_[2]) if len(t_) > 2 and t_[2].isdigit() else 0
    vd = int(t_[3]) if len(t_) > 3 and t_[3].isdigit() else 0
    codes = P()["codes"]
    if not re.fullmatch(r"[A-Z0-9_\-]{3,20}", code) or code in codes or not 1 <= pct <= 95:
        return None
    codes[code] = {"type": "discount", "percent": pct, "max": mx, "used": [], "exp": time.time() + vd * 86400 if vd else 0}
    save()
    return code


def set_festival(text):
    t_ = text.translate(FA_DIGITS).split()
    if len(t_) < 2 or not t_[0].isdigit() or not t_[1].isdigit():
        return None
    pct, days = int(t_[0]), int(t_[1])
    if not 1 <= pct <= 95 or not 1 <= days <= 90:
        return None
    P()["festival"] = {"percent": pct, "until": time.time() + days * 86400}
    save()
    return f"✅ جشنواره‌ی {pct}٪ تا {fmt_ts(P()['festival']['until'])} فعال شد."


def codes_page():
    h, pl = [], []
    for code, c in P()["codes"].items():
        what = f"هدیه {c['days']} روز" if c["type"] == "gift" else f"تخفیف {c['percent']}٪"
        used = len(c["used"])
        cap = f"{used}/{c['max']} (مانده: {c['max'] - used})" if c.get("max") else f"{used}/∞"
        exp = f" | تا {fmt_ts(c['exp'])}" if c.get("exp") else ""
        h.append(f"<code>{esc(code)}</code> — {what} — استفاده: {cap}{exp}")
        pl.append(f"{code} — {what} — استفاده: {cap}{exp}")
    head, tail = "🎟 کدهای آیدی\n\n", "\n\n👁 دیدن استفاده‌کننده‌ها | 🗑 حذف کد"
    text = batch2.rich(head + ("\n".join(h) or "کدی وجود ندارد.") + tail, head + ("\n".join(pl) or "کدی وجود ندارد.") + tail)
    rows = [[b(f"👁 {c}", f"o:iqcv:{c}"), b("🗑", f"o:iqcx:{c}")] for c in list(P()["codes"])[:20]]
    rows.append([b("➕ کد هدیه", "o:iqcg"), b("➕ کد تخفیف", "o:iqcd")])
    rows.append([b("◄ بازگشت", "o:iq")])
    return text, Markup(rows)


def code_detail(code):
    c = P()["codes"].get(code)
    if not c:
        return None
    h, pl = [], []
    for i, uid in enumerate(c["used"], 1):
        info = G.get("people", {}).get(str(uid), {})
        handle = f"@{info['username']}" if info.get("username") else "ندارد"
        name = info.get("name") or "—"
        h.append(f"{i}. {esc(handle)} — <code>{uid}</code> — {esc(name)}")
        pl.append(f"{i}. {handle} — {uid} — {name}")
    what = f"هدیه {c['days']} روز" if c["type"] == "gift" else f"تخفیف {c['percent']}٪"
    cap = f"{len(c['used'])}/{c['max']}" if c.get("max") else f"{len(c['used'])}/∞"
    head = f"🎟 {code}\n{what} | استفاده: {cap}\n\nاستفاده‌کننده‌ها:\n"
    return batch2.rich(head + ("\n".join(h) or "هنوز کسی استفاده نکرده."), head + ("\n".join(pl) or "هنوز کسی استفاده نکرده."))


def report_text():
    p, now = P(), time.time()
    good = [x for x in p["payments"] if x.get("stars") and not x.get("flag")]

    def agg(since):
        xs = [x for x in good if x["ts"] >= since]
        return len(xs), sum(x["stars"] for x in xs)

    n1, s1 = agg(now - 86400)
    n7, s7 = agg(now - 7 * 86400)
    n30, s30 = agg(now - 30 * 86400)
    na, sa = agg(0)
    by = {}
    for x in good:
        by[x["days"]] = by.get(x["days"], 0) + 1
    top = max(by.items(), key=lambda kv: kv[1]) if by else None
    buyers = {}
    for x in good:
        buyers[x["uid"]] = buyers.get(x["uid"], 0) + 1
    searches = sum(u["n"] for u in p["usage"].values() if u["day"] == today())
    active = sum(1 for s in p["subs"].values() if s["exp"] > now)
    return (
        "📈 گزارش فروش اشتراک آیدی\n\n"
        f"۲۴ ساعت: {n1} خرید — {s1} ⭐\nهفته: {n7} خرید — {s7} ⭐\nماه: {n30} خرید — {s30} ⭐\nکل: {na} خرید — {sa} ⭐\n\n"
        f"خریدارها: {len(buyers)} (تمدیدکننده: {sum(1 for v in buyers.values() if v > 1)})\n"
        f"اشتراک فعال: {active} | تست رایگان گرفته‌شده: {len(p['trials'])}\n"
        f"جستجوهای امروز: {searches}\n"
        f"پرطرفدارترین پلن: {str(top[0]) + ' روزه (' + str(top[1]) + ' خرید)' if top else 'ندارد'}"
    )


def audience(kind):
    p, now = P(), time.time()
    if kind == "active":
        return [int(u) for u, s in p["subs"].items() if s["exp"] > now]
    if kind == "expired":
        return [int(u) for u, s in p["subs"].items() if s["exp"] <= now]
    paid = {x["uid"] for x in p["payments"] if x.get("stars")}
    if kind == "trial":
        return [u for u in p["trials"] if u not in paid]
    return sorted(paid)


async def export_customers(bot):
    p, now = P(), time.time()
    rows = [["user_id", "username", "name", "status", "expires", "total_stars", "purchases"]]
    ids = {int(u) for u in p["subs"]} | {x["uid"] for x in p["payments"]}
    for uid in sorted(ids):
        s = p["subs"].get(str(uid))
        pays = [x for x in p["payments"] if x["uid"] == uid and x.get("stars")]
        info = G.get("people", {}).get(str(uid), {})
        rows.append([uid, info.get("username", ""), info.get("name", ""), "active" if s and s["exp"] > now else "inactive",
                     fmt_ts(s["exp"]) if s else "", sum(x["stars"] for x in pays), len(pays)])
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    bio = io.BytesIO(("\ufeff" + out.getvalue()).encode("utf-8"))
    await bot.send_document(OWNER_ID, bio, filename="id-customers.csv", caption=f"📤 {len(rows) - 1} مشتری")


async def handle_iq(q, context, act, a):
    p, ud, chat_id, now = P(), context.user_data, q.message.chat_id, time.time()
    home = Markup([[b("◄ بازگشت", "o:iq")]])

    async def ask(state, prompt):
        ud["await"] = state
        await context.bot.send_message(chat_id, prompt + "\n(برای لغو: /cancel)")

    async def plans_page():
        await show_pv(q, context, plans_owner_text(), plans_owner_kb())

    async def plan_page(days):
        x = find_plan(days)
        if not x:
            await plans_page()
            return
        text = f"💰 {plan_label(x)}\n\nمدت: {x['days']} روز\nقیمت: {x['stars']} استار"
        if x["stars"] == 0:
            text += "\n(قیمت ۰ یعنی تست رایگان)"
        await show_pv(q, context, text, Markup([
            [b("✏️ تغییر قیمت", f"o:iqpe:{days}")],
            [b("⬆️", f"o:iqpu:{days}"), b("⬇️", f"o:iqpv:{days}"), b("🗑 حذف", f"o:iqpd:{days}")],
            [b("◄ بازگشت", "o:iqp")],
        ]))

    if act == "iq":
        await show_pv(q, context, iq_text(), iq_kb())
    elif act == "iqp":
        await plans_page()
    elif act == "iqpi":
        await plan_page(int(a[0]))
    elif act == "iqpa":
        await ask({"step": "iq_plan_days", "trial": False}, "مدت پلن را به روز بفرستید (مثلاً 30):")
    elif act == "iqpt":
        await ask({"step": "iq_plan_days", "trial": True}, "مدت تست رایگان را به روز بفرستید (مثلاً 1):")
    elif act == "iqpe":
        await ask({"step": "iq_plan_price", "days": int(a[0])}, "قیمت جدید را به استار بفرستید (مثلاً 1500؛ 0 یعنی رایگان):")
    elif act == "iqpd":
        await show_pv(q, context, "🗑 این پلن حذف شود؟",
                      Markup([[b("✅ بله، حذف کن", f"o:iqpdy:{a[0]}")], [b("❌ نه", f"o:iqpi:{a[0]}")]]))
    elif act == "iqpdy":
        p["plans"] = [x for x in p["plans"] if x["days"] != int(a[0])]
        save()
        await plans_page()
    elif act in ("iqpu", "iqpv"):
        lst = p["plans"]
        i = next((n for n, x in enumerate(lst) if x["days"] == int(a[0])), None)
        j = None if i is None else (i - 1 if act == "iqpu" else i + 1)
        if i is not None and 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            save()
        await plan_page(int(a[0]))
    elif act == "iqs":
        items = sorted(p["subs"].items(), key=lambda kv: -kv[1]["exp"])[:30]
        rows = []
        for uid, s in items:
            tag = f"{int((s['exp'] - now) // 86400)} روز" if s["exp"] > now else "منقضی"
            info = G.get("people", {}).get(uid, {})
            who = f"@{info['username']}" if info.get("username") else uid
            rows.append([b(f"{who} · {tag}", f"o:iqsi:{uid}")])
        rows.append([b("🎁 اهدای اشتراک", "o:iqsg")])
        rows.append([b("◄ بازگشت", "o:iq")])
        await show_pv(q, context, f"👥 مشترک‌های آیدی ({len(p['subs'])})", Markup(rows))
    elif act == "iqsi":
        det = sub_detail(a[0])
        if det is None:
            await show_pv2(q, context, "اشتراکی پیدا نشد.", Markup([[b("◄ بازگشت", "o:iqs")]]))
        else:
            await show_pv2(q, context, det, Markup([
                [b("⏳ افزودن یا کم کردن روز", f"o:iqsa:{a[0]}")],
                [b("♻️ صفر کردن (برای دریافت دوباره)", f"o:iqsr:{a[0]}")],
                [b("🗑 لغو اشتراک", f"o:iqsx:{a[0]}")],
                [b("◄ بازگشت", "o:iqs")],
            ]))
    elif act == "iqsa":
        await ask({"step": "iq_sub_add", "uid": a[0]}, "تعداد روز را بفرستید (برای کم کردن عدد منفی، مثلاً -5):")
    elif act == "iqsg":
        await ask({"step": "iq_grant"}, "آیدی کاربر و تعداد روز را بفرستید؛ مثال:\n123456789 30")
    elif act == "iqsr":
        await show_pv(
            q, context,
            f"♻️ صفر کردن اشتراک آیدی کاربر {a[0]}\n\nاشتراکش حذف می‌شود و تست رایگان و کدهای هدیه و تخفیف دوباره برایش آزاد می‌شود. "
            "سابقه‌ی پرداخت‌ها می‌ماند.\n\nادامه می‌دهید؟",
            Markup([[b("✅ بله، صفر کن", f"o:iqsry:{a[0]}")], [b("❌ نه", f"o:iqsi:{a[0]}")]]),
        )
    elif act == "iqsry":
        had = await reset_id_user(context, int(a[0]))
        await show_pv(q, context, f"✅ انجام شد. اشتراک: {'حذف شد' if had else 'نداشت'}؛ تست و کدها آزاد شد.",
                      Markup([[b("◄ مشترک‌ها", "o:iqs")]]))
    elif act == "iqsx":
        await show_pv(q, context, f"🗑 اشتراک آیدی کاربر {a[0]} لغو شود؟",
                      Markup([[b("✅ بله", f"o:iqsxy:{a[0]}")], [b("❌ نه", f"o:iqsi:{a[0]}")]]))
    elif act == "iqsxy":
        p["subs"].pop(a[0], None)
        save()
        await show_pv(q, context, "✅ لغو شد.", Markup([[b("◄ مشترک‌ها", "o:iqs")]]))
    elif act == "iqc":
        text, kb = codes_page()
        await show_pv2(q, context, text, kb)
    elif act == "iqcg":
        await ask({"step": "iq_gift"}, "مدت (روز) و تعداد نفرات را بفرستید؛ مثال:\n30 5\n(یک کد؛ ۵ نفر، هر کدام ۳۰ روز)\nاسم دلخواه: 30 5 EID")
    elif act == "iqcd":
        await ask({"step": "iq_disc"}, "کد، درصد، تعداد استفاده و روز اعتبار را بفرستید؛ مثال:\nOFF20 20 50 7\n(دو آخری اختیاری؛ ۰ یعنی نامحدود)")
    elif act == "iqcx":
        p["codes"].pop(a[0], None)
        save()
        text, kb = codes_page()
        await show_pv2(q, context, text, kb)
    elif act == "iqcv":
        det = code_detail(a[0]) or "این کد وجود ندارد."
        await show_pv2(q, context, det, Markup([[b("🗑 حذف کد", f"o:iqcx:{a[0]}")], [b("◄ بازگشت", "o:iqc")]]))
    elif act == "iqf":
        f = p["festival"]
        on = f and f["until"] > now
        text = "🎉 جشنواره‌ی اشتراک آیدی\n\n" + (f"فعال: {f['percent']}٪ تا {fmt_ts(f['until'])}" if on else "خاموش")
        rows = [[b("▶️ شروع جشنواره", "o:iqfs")]]
        if on:
            rows.append([b("⏹ پایان جشنواره", "o:iqfx")])
        rows.append([b("◄ بازگشت", "o:iq")])
        await show_pv(q, context, text, Markup(rows))
    elif act == "iqfs":
        await ask({"step": "iq_fest"}, "درصد تخفیف و تعداد روز را بفرستید؛ مثال:\n20 3\n(۲۰٪ برای ۳ روز)")
    elif act == "iqfx":
        p["festival"] = None
        save()
        await show_pv(q, context, iq_text(), iq_kb())
    elif act == "iqr":
        await show_pv(q, context, report_text(), Markup([[b("🔄 تازه‌سازی", "o:iqr")], [b("◄ بازگشت", "o:iq")]]))
    elif act == "iqy":
        last = [x for x in p["payments"] if x.get("stars")][-10:][::-1]
        lines = [f"{fmt_ts(x['ts'])} | {x['uid']} | {x['days']} روز | {x['stars']}⭐" + (" ⚠️" if x.get("flag") else "") for x in last]
        total = sum(x["stars"] for x in p["payments"] if x.get("stars") and not x.get("flag"))
        await show_pv(q, context, "🧾 ۱۰ پرداخت آخر\n\n" + ("\n".join(lines) or "پرداختی ثبت نشده است.") + f"\n\nمجموع: {total} ⭐", home)
    elif act == "iqt":
        labels = [("active", "✅ اشتراک‌های فعال"), ("expired", "⌛ منقضی‌شده‌ها"), ("trial", "🎁 فقط تست‌گرفته‌ها"), ("buyers", "💰 همه‌ی خریدارها")]
        rows = [[b(f"{n} ({len(audience(k))})", f"o:iqtu:{k}")] for k, n in labels]
        rows.append([b("◄ بازگشت", "o:iq")])
        await show_pv(q, context, "📢 پیام هدفمند (آیدی)\n\nمخاطب را انتخاب کنید:", Markup(rows))
    elif act == "iqtu":
        await ask({"step": "iq_tbc", "kind": a[0]}, "متن پیام را بفرستید:")
    elif act == "iqtbcy":
        ids, text = ud.pop("iq_tbc", ([], ""))
        if ids and text:
            spawn(m.broadcast(context, ids, text))
            await show_pv(q, context, "⏳ ارسال شروع شد؛ نتیجه را برایتان می‌فرستم.", home)
    elif act == "iqex":
        try:
            await export_customers(context.bot)
        except Exception as e:
            await context.bot.send_message(chat_id, f"❌ ارسال فایل ممکن نشد: {e}")
    elif act == "iql":
        if a and a[0] in "+-":
            cur = p["daily_limit"] if p["daily_limit"] in LIMIT_STEPS else 20
            i = LIMIT_STEPS.index(cur) + (1 if a[0] == "+" else -1)
            p["daily_limit"] = LIMIT_STEPS[max(0, min(len(LIMIT_STEPS) - 1, i))]
            save()
        await show_pv(q, context, iq_text(), iq_kb())
    elif act == "iqen":
        p["enabled"] = not p["enabled"]
        save()
        await show_pv(q, context, iq_text(), iq_kb())
    elif act == "iqw":
        await ask({"step": "iq_welcome"}, f"متن فعلی:\n\n{p['welcome'] or DEFAULT_INTRO}\n\nمتن جدید معرفی را بفرستید.\nبرای برگشت به متن اصلی بنویسید: پیش‌فرض")


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or not act.startswith("iq"):
        return await _old_on_owner(update, context)
    await safe_answer(q)
    await handle_iq(q, context, act, parts[2:])


#END
IQ_STEPS = {"iq_plan_days", "iq_plan_stars", "iq_plan_price", "iq_sub_add", "iq_grant", "iq_gift", "iq_disc", "iq_fest", "iq_tbc", "iq_welcome"}


def num(text):
    s = text.strip().translate(FA_DIGITS)
    return int(s) if s.lstrip("-").isdigit() else None


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if not st or msg is None or not msg.text:
        return await _old_pv_state(update, context)
    step, text = st.get("step"), msg.text.strip()
    if step == "idcode_in":
        ud.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        if text.startswith("/"):
            return False
        p = P()
        code = text.upper()
        info = p["codes"].get(code)
        if info and info["type"] == "gift":
            if user.id in info["used"]:
                await msg.reply_text("ℹ️ شما قبلاً از این کد استفاده کرده‌اید.")
                return True
            if info.get("max") and len(info["used"]) >= info["max"]:
                await msg.reply_text("⛔ ظرفیت این کد تکمیل شده است.")
                return True
            info["used"].append(user.id)
            activate_id(user.id, info["days"], 0, f"idgift:{code}")
            save()
            await msg.reply_text(f"🎁 کد هدیه فعال شد! {fa(info['days'])} روز اشتراک پیدا کردن آیدی گرفتید.\n\n{id_status_text(user.id)}")
            used, cap = len(info["used"]), info.get("max") or 0
            extra = f"کد: {code} | مدت: {info['days']} روز | ظرفیت: {used}/{cap or '∞'}"
            if cap and used >= cap:
                extra += " | ✅ ظرفیت تکمیل شد"
            await notify_id(context, "🎟 کد هدیه آیدی استفاده شد", user.id, extra)
        elif batch2.valid_code(info, user.id, "discount"):
            p["user_codes"][str(user.id)] = code
            save()
            await msg.reply_text(f"✅ کد تخفیف اعمال شد ({fa(info['percent'])}٪).", reply_markup=plans_kb(user.id))
        else:
            await msg.reply_text("❌ کد نامعتبر است، قبلاً استفاده شده یا منقضی شده.")
        return True
    if user.id != OWNER_ID or step not in IQ_STEPS:
        return await _old_pv_state(update, context)
    back = Markup([[b("◄ فروش آیدی", "o:iq")]])
    if text.lower() in ("/cancel", "لغو"):
        ud.pop("await", None)
        await msg.reply_text("لغو شد.", reply_markup=back)
        return True
    p, n = P(), num(text)
    if step == "iq_plan_days":
        if n is None or not 1 <= n <= 365:
            await msg.reply_text("یک عدد بین ۱ تا ۳۶۵ بفرستید.")
        elif find_plan(n):
            await msg.reply_text("پلنی با این مدت وجود دارد. عدد دیگری بفرستید.")
        elif st.get("trial"):
            p["plans"].append({"days": n, "stars": 0})
            save()
            ud.pop("await", None)
            await msg.reply_text("✅ تست رایگان اضافه شد.", reply_markup=back)
        else:
            ud["await"] = {"step": "iq_plan_stars", "days": n}
            await msg.reply_text("قیمت را به استار بفرستید (مثلاً 1500):")
    elif step == "iq_plan_stars":
        if n is None or not 0 <= n <= 1000000:
            await msg.reply_text("یک عدد بین ۰ تا ۱۰۰۰۰۰۰ بفرستید.")
        else:
            p["plans"].append({"days": st["days"], "stars": n})
            save()
            ud.pop("await", None)
            await msg.reply_text("✅ پلن اضافه شد.", reply_markup=back)
    elif step == "iq_plan_price":
        x = find_plan(st["days"])
        if n is None or not 0 <= n <= 1000000:
            await msg.reply_text("یک عدد بین ۰ تا ۱۰۰۰۰۰۰ بفرستید.")
        else:
            if x:
                x["stars"] = n
                save()
            ud.pop("await", None)
            await msg.reply_text("✅ قیمت عوض شد.", reply_markup=back)
    elif step == "iq_sub_add":
        s = p["subs"].get(st["uid"])
        if not s or n is None:
            await msg.reply_text("یک عدد بفرستید (مثلاً 7 یا -5).")
        else:
            s["exp"] += n * 86400
            if n > 0:
                s["expired"] = s["notified"] = s["n3"] = False
            save()
            ud.pop("await", None)
            await msg.reply_text(f"✅ انقضای جدید: {fmt_ts(s['exp'])}", reply_markup=back)
    elif step == "iq_grant":
        t_ = text.translate(FA_DIGITS).split()
        if len(t_) != 2 or not all(x.isdigit() for x in t_):
            await msg.reply_text("مثال: 123456789 30")
        else:
            s = activate_id(int(t_[0]), int(t_[1]), 0, "grant")
            ud.pop("await", None)
            await msg.reply_text(f"✅ اشتراک تا {fmt_ts(s['exp'])} فعال شد.", reply_markup=back)
            try:
                await context.bot.send_message(int(t_[0]), "✅ اشتراک پیدا کردن آیدی شما فعال شد.",
                                               reply_markup=Markup([[b("🔎 باز کردن", "m:id")]]))
            except Exception:
                pass
    elif step == "iq_gift":
        code = make_gift(text)
        if not code:
            await msg.reply_text("مثال: 30 5  (یک کد؛ ۵ نفر، هر کدام ۳۰ روز)\nاسم دلخواه: 30 5 EID")
        else:
            ud.pop("await", None)
            c = p["codes"][code]
            await send_rich(
                context.bot, msg.chat_id,
                f"🎁 کد هدیه‌ی آیدی ساخته شد\n\nکد: <code>{esc(code)}</code>\nمدت: {c['days']} روز\nظرفیت: {c['max']} نفر (هر نفر یک بار)",
                f"🎁 کد هدیه‌ی آیدی ساخته شد\n\nکد: {code}\nمدت: {c['days']} روز\nظرفیت: {c['max']} نفر (هر نفر یک بار)",
            )
    elif step == "iq_disc":
        code = make_disc(text)
        if not code:
            await msg.reply_text("مثال: OFF20 20 50 7\n(کد، درصد، تعداد استفاده، روز اعتبار؛ دو آخری اختیاری)")
        else:
            ud.pop("await", None)
            await msg.reply_text(f"✅ کد {code} ساخته شد.", reply_markup=back)
    elif step == "iq_fest":
        res = set_festival(text)
        if not res:
            await msg.reply_text("مثال: 20 3  (۲۰٪ برای ۳ روز)")
        else:
            ud.pop("await", None)
            await msg.reply_text(res, reply_markup=back)
    elif step == "iq_tbc":
        ids = audience(st["kind"])
        ud.pop("await", None)
        ud["iq_tbc"] = (ids, text)
        await msg.reply_text(
            f"پیش‌نمایش:\n\n{text}\n\nارسال به {len(ids)} نفر؟",
            reply_markup=Markup([[b("✅ ارسال", "o:iqtbcy")], [b("❌ لغو", "o:iq")]]),
        )
    elif step == "iq_welcome":
        if text.replace("\u200c", "").replace(" ", "") == "پیشفرض":
            p["welcome"] = ""
        else:
            p["welcome"] = text
        save()
        ud.pop("await", None)
        await msg.reply_text("✅ ثبت شد.", reply_markup=back)
    return True


for _mod in list(sys.modules.values()):
    try:
        if callable(getattr(_mod, "owner_kb", None)) and getattr(_mod, "owner_kb") is not owner_kb:
            _mod.owner_kb = owner_kb
    except Exception:
        pass
shop.menu = menu
shop.on_shop = on_shop
shop.pre_checkout = pre_checkout
shop.on_paid = on_paid
m.handle_pv = handle_pv
m.pv_state = pv_state
m.on_owner = on_owner
m.post_init = post_init
restore.ensure_g = ensure_g
walletfix.since_last = since_last
walletfix.wallet_text = wallet_text
P()

if __name__ == "__main__":
    m.main()


#END
