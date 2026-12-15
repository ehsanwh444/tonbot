import owner2
import main as m
from main import *
from telegram import LabeledPrice
from telegram.ext import Application, PreCheckoutQueryHandler

PLANS = [(10, 4000), (20, 7000), (30, 14000)]
MAX_GROUPS = int(getattr(config, "MAX_GROUPS", 1))
INVOICE_PHOTO = getattr(config, "INVOICE_PHOTO", "")
BOT_LINK = ADD_LINK.split("?")[0]
FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
WELCOME = (
    "سلام خدمت شما 🌹\n\nاین ربات خصوصی است.\n"
    "برای تهیه اشتراک از دکمه‌ی زیر استفاده کنید."
)

G.setdefault("subs", {})
G.setdefault("payments", [])
G.setdefault("allow", [])

_old_gate = m.gate
_old_handle_pv = m.handle_pv
_old_owner_cmd = m.owner_cmd
_old_post_init = m.post_init
_orig_polling = Application.run_polling


def fa(n):
    return str(n).translate(FA)


def stars_label(stars):
    return f"{fa(stars // 1000)} هزار ⭐" if stars % 1000 == 0 else f"{fa(stars)} ⭐"


def fmt_ts(ts):
    return datetime.fromtimestamp(ts, timezone(timedelta(minutes=210))).strftime("%Y-%m-%d %H:%M")


def get_sub(uid):
    s = G["subs"].get(str(uid))
    return s if s and s["exp"] > time.time() else None


def activate(uid, days, stars, charge):
    now = time.time()
    s = G["subs"].get(str(uid))
    if s and s["exp"] > now:
        s["exp"] += days * 86400
    else:
        s = {"exp": now + days * 86400, "groups": []}
        G["subs"][str(uid)] = s
    s["notified"] = False
    s["expired"] = False
    G["payments"].append({"uid": uid, "days": days, "stars": stars, "charge": charge, "ts": now})
    save()
    return s


def plans_kb():
    rows = [[b(f"{fa(d)} روز — {stars_label(s)}", f"m:buy:{d}")] for d, s in PLANS]
    rows.append([b("◄ بازگشت", "m:menu")])
    return Markup(rows)


def status_text(uid):
    s = get_sub(uid)
    left = max(0, int((s["exp"] - time.time()) // 86400))
    glist = "\n".join(f"▸ {DB.get(g, {}).get('title') or g}" for g in s["groups"]) or "▸ هنوز گروهی اضافه نشده"
    return (
        f"✅ اشتراک شما فعال است\n\nانقضا: {fmt_ts(s['exp'])}\nباقی‌مانده: {fa(left)} روز\n\n"
        f"گروه‌های فعال ({fa(len(s['groups']))} از {fa(MAX_GROUPS)}):\n{glist}\n\n"
        "برای فعال کردن ربات در گروه، دکمه‌ی «افزودن ربات به گروه» را بزنید و گروه خود را انتخاب کنید؛ "
        "گروه به‌صورت خودکار مجاز می‌شود."
    )


def status_kb(uid):
    s = get_sub(uid)
    rows = [[Btn("➕ افزودن ربات به گروه", url=ADD_LINK)]]
    for g in s["groups"]:
        rows.append([b(f"🗑 حذف {DB.get(g, {}).get('title') or g}", f"m:rm:{g}")])
    rows.append([b("🔄 تمدید اشتراک", "m:plans")])
    return Markup(rows)


def menu(uid):
    if get_sub(uid):
        return status_text(uid), status_kb(uid)
    return WELCOME, Markup([[b("🛒 تهیه اشتراک بات", "m:plans")]])


async def send_plan_invoice(context, chat_id, uid, days, stars):
    extra = {}
    if INVOICE_PHOTO:
        extra = {"photo_url": INVOICE_PHOTO, "photo_width": 512, "photo_height": 512}
    try:
        await context.bot.send_invoice(
            chat_id,
            f"اشتراک {fa(days)} روزه {BOT_NAME}",
            f"فعال‌سازی ربات برای یک گروه به مدت {fa(days)} روز",
            f"sub:{uid}:{days}",
            currency="XTR",
            prices=[LabeledPrice(f"اشتراک {fa(days)} روزه", stars)],
            **extra,
        )
    except Exception as e:
        logging.warning("invoice failed: %s", e)
        await context.bot.send_message(chat_id, "⚠️ ارسال فاکتور پرداخت ممکن نشد. کمی بعد دوباره تلاش کنید.")
        await notify_owner(context, f"⚠️ ارسال فاکتور برای {uid} ناموفق بود:\n{e}")


async def handle_pv(update, context):
    user, msg = update.effective_user, update.effective_message
    if user.id == OWNER_ID:
        return await _old_handle_pv(update, context)
    if user.id not in G["users"]:
        G["users"].append(user.id)
        save()
    if await m.pv_state(update, context):
        return
    cmd, _ = m.parse_cmd((msg.text or "").strip())
    if cmd == "id":
        await msg.reply_text(f"🆔 {user.id}")
        return
    text, kb = menu(user.id)
    await msg.reply_text(text, reply_markup=kb)


async def on_shop(update, context):
    q = update.callback_query
    uid = q.from_user.id
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else "menu"
    await safe_answer(q)
    if act == "menu":
        text, kb = menu(uid)
        await show_pv(q, context, text, kb)
    elif act == "plans":
        await show_pv(q, context, "💎 نرخ اشتراک\n\nپلن موردنظر خود را انتخاب کنید:", plans_kb())
    elif act == "buy":
        days = int(parts[2])
        stars = dict(PLANS).get(days)
        if stars:
            await send_plan_invoice(context, q.message.chat_id, uid, days, stars)
    elif act == "rm":
        gid, s = parts[2], get_sub(uid)
        if s and gid in s["groups"]:
            s["groups"].remove(gid)
            if gid in G["allow"]:
                G["allow"].remove(gid)
            save()
            try:
                await context.bot.leave_chat(int(gid))
            except Exception:
                pass
        text, kb = menu(uid)
        await show_pv(q, context, text, kb)


async def pre_checkout(update, context):
    q = update.pre_checkout_query
    payload = q.invoice_payload or ""
    ok = q.currency == "XTR" and (payload.startswith("sub:") or payload.startswith("test:"))
    if ok and payload.startswith("sub:"):
        try:
            p = payload.split(":")
            ok = int(p[1]) == q.from_user.id and dict(PLANS).get(int(p[2])) == q.total_amount
        except Exception:
            ok = False
    await q.answer(ok=ok, error_message=None if ok else "پرداخت نامعتبر است.")


async def on_paid(update, context):
    msg, user = update.effective_message, update.effective_user
    sp = msg.successful_payment
    charge = sp.telegram_payment_charge_id
    if any(p.get("charge") == charge for p in G["payments"]):
        return
    payload = sp.invoice_payload or ""
    if payload.startswith("test:"):
        await msg.reply_text("✅ پرداخت تست موفق بود؛ پرداخت استارز در این پیام‌رسان کار می‌کند.")
        return
    try:
        p = payload.split(":")
        payer, days = int(p[1]), int(p[2])
    except Exception:
        await notify_owner(context, f"⚠️ پرداخت نامعتبر از {user.id}: {payload} ({sp.total_amount} {sp.currency})")
        return
    if payer != user.id or dict(PLANS).get(days) != sp.total_amount or sp.currency != "XTR":
        G["payments"].append({"uid": user.id, "days": 0, "stars": sp.total_amount, "charge": charge, "ts": time.time(), "flag": True})
        save()
        await notify_owner(context, f"⚠️ پرداخت نیازمند بررسی از {user.id}: {payload} ({sp.total_amount} {sp.currency})")
        await msg.reply_text("پرداخت شما ثبت شد ولی نیاز به بررسی دارد؛ به‌زودی پیگیری می‌شود.")
        return
    activate(user.id, days, sp.total_amount, charge)
    await msg.reply_text(f"✅ پرداخت با موفقیت انجام شد!\n\n{status_text(user.id)}", reply_markup=status_kb(user.id))
    await notify_owner(context, f"💰 خرید جدید: {user.full_name} ({user.id})\n{days} روز — {sp.total_amount} ⭐")


async def gate(update, context):
    user, chat, msg = update.effective_user, update.effective_chat, update.effective_message
    if update.pre_checkout_query is not None:
        return
    if user is None or chat is None:
        return await _old_gate(update, context)
    if chat.type == ChatType.PRIVATE and user.id != OWNER_ID:
        if G.get("off") or user.id in G["gbans"]:
            raise ApplicationHandlerStop
        return
    if G.get("restrict") and chat.type in GROUP_TYPES and user.id != OWNER_ID and str(chat.id) not in G["allow"]:
        added = msg is not None and msg.new_chat_members and any(
            u.id == context.bot.id for u in msg.new_chat_members
        )
        if added:
            s = get_sub(user.id)
            if s and len(s["groups"]) < MAX_GROUPS and str(chat.id) not in s["groups"]:
                s["groups"].append(str(chat.id))
                G["allow"].append(str(chat.id))
                save()
                try:
                    await context.bot.send_message(user.id, f"✅ گروه «{chat.title}» با موفقیت فعال شد.")
                except Exception:
                    pass
            else:
                try:
                    await context.bot.send_message(
                        chat.id, f"⛔ این ربات خصوصی است. برای تهیه اشتراک به پیوی ربات مراجعه کنید:\n{BOT_LINK}"
                    )
                except Exception:
                    pass
    await _old_gate(update, context)


async def owner_cmd(update, context, cmd, args):
    msg = update.effective_message
    now = time.time()
    if cmd == "grant":
        if len(args) < 2 or not args[0].isdigit() or not args[1].isdigit():
            await msg.reply_text("مثال: /grant آیدی_کاربر تعداد_روز")
            return
        s = activate(int(args[0]), int(args[1]), 0, "grant")
        await msg.reply_text(f"✅ اشتراک تا {fmt_ts(s['exp'])} فعال شد.")
        try:
            await context.bot.send_message(
                int(args[0]), "✅ اشتراک شما فعال شد.",
                reply_markup=Markup([[Btn("➕ افزودن ربات به گروه", url=ADD_LINK)]]),
            )
        except Exception:
            pass
    elif cmd == "revokesub":
        s = G["subs"].pop(args[0], None) if args else None
        if s:
            for gid in s["groups"]:
                if gid in G["allow"]:
                    G["allow"].remove(gid)
                try:
                    await context.bot.leave_chat(int(gid))
                except Exception:
                    pass
            save()
            await msg.reply_text("✅ اشتراک لغو شد.")
        else:
            await msg.reply_text("مثال: /revokesub آیدی_کاربر")
    elif cmd == "subs":
        lines = [
            f"{uid} | {'فعال' if s['exp'] > now else 'منقضی'} | تا {fmt_ts(s['exp'])} | گروه: {len(s['groups'])}"
            for uid, s in G["subs"].items()
        ]
        total = sum(p["stars"] for p in G["payments"])
        await msg.reply_text("📋 اشتراک‌ها\n\n" + ("\n".join(lines) or "اشتراکی ثبت نشده است.") + f"\n\nمجموع استارز دریافتی: {total}")
    elif cmd == "testpay":
        try:
            await context.bot.send_invoice(
                msg.chat_id, "تست پرداخت", "تست پرداخت ۱ استار", "test:1",
                currency="XTR", prices=[LabeledPrice("تست", 1)],
            )
        except Exception as e:
            await msg.reply_text(f"❌ فاکتور ارسال نشد: {e}")
    else:
        await _old_owner_cmd(update, context, cmd, args)


async def sub_watcher(app):
    while True:
        await asyncio.sleep(60)
        try:
            now = time.time()
            for uid, s in list(G["subs"].items()):
                if s["exp"] <= now and not s.get("expired"):
                    s["expired"] = True
                    for gid in list(s["groups"]):
                        if gid in G["allow"]:
                            G["allow"].remove(gid)
                        try:
                            await app.bot.send_message(int(gid), "⛔ اشتراک این گروه به پایان رسید. برای تمدید به پیوی ربات مراجعه کنید.")
                            await app.bot.leave_chat(int(gid))
                        except Exception:
                            pass
                    s["groups"] = []
                    save()
                    try:
                        await app.bot.send_message(
                            int(uid), "⛔ اشتراک شما به پایان رسید.",
                            reply_markup=Markup([[b("🔄 تمدید اشتراک", "m:plans")]]),
                        )
                    except Exception:
                        pass
                elif 0 < s["exp"] - now < 86400 and not s.get("notified"):
                    s["notified"] = True
                    save()
                    try:
                        await app.bot.send_message(
                            int(uid), "⏰ اشتراک شما کمتر از ۲۴ ساعت دیگر تمام می‌شود.",
                            reply_markup=Markup([[b("🔄 تمدید اشتراک", "m:plans")]]),
                        )
                    except Exception:
                        pass
        except Exception as e:
            logging.warning("sub watcher: %s", e)


async def post_init(app):
    await _old_post_init(app)
    app.add_handler(PreCheckoutQueryHandler(pre_checkout))
    app.add_handler(MessageHandler(filters.SUCCESSFUL_PAYMENT, on_paid))
    app.add_handler(CallbackQueryHandler(on_shop, pattern=r"^m:"))
    spawn(sub_watcher(app))


def _polling(self, *args, **kwargs):
    au = list(kwargs.get("allowed_updates") or [])
    if "pre_checkout_query" not in au:
        au.append("pre_checkout_query")
    kwargs["allowed_updates"] = au
    return _orig_polling(self, *args, **kwargs)


Application.run_polling = _polling
m.gate = gate
m.handle_pv = handle_pv
m.owner_cmd = owner_cmd
m.post_init = post_init
m.OWNER_CMDS.update({"grant", "revokesub", "subs", "testpay"})

if __name__ == "__main__":
    m.main()


#END
