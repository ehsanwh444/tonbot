import asyncio
import csv
import secrets
import finder
import batch1
import shop
import panel2
import main as m
from main import *
from telegram import LabeledPrice
from batch1 import send_rich, show_pv2

PAY_LOCK = asyncio.Lock()
BARE_MAX_DIGITS = 5

for _k, _v in (("codes", {}), ("user_codes", {}), ("pending_price", {}), ("assistants", []),
               ("ref_days", 3), ("grace_days", 2), ("festival", None)):
    G.setdefault(_k, _v)
G.setdefault("refs", {})
G["refs"].setdefault("by", {})
G["refs"].setdefault("rewarded", [])

_old_activate = shop.activate
_old_on_paid = shop.on_paid
_old_on_shop = shop.on_shop
_old_menu = shop.menu


def parse_mute_args(args):
    args = [a.translate(FA_DIGITS) for a in args]
    dur, out, i = None, [], 0
    while i < len(args):
        a = args[i]
        mt = DUR_RE.match(a)
        if mt and dur is None:
            digits, unit = mt.group(1), mt.group(2).lower()
            if unit == "":
                nxt = args[i + 1].lower() if i + 1 < len(args) else ""
                if nxt in UNITS:
                    dur, i = int(digits) * UNITS[nxt], i + 2
                    continue
                if len(digits) <= BARE_MAX_DIGITS:
                    dur, i = int(digits) * 60, i + 1
                    continue
            elif unit in UNITS:
                dur, i = int(digits) * UNITS[unit], i + 1
                continue
        out.append(a)
        i += 1
    return dur, out


async def c_mute(update, context, d, cmd, rest, args):
    msg = update.effective_message
    dur, targs = parse_mute_args(args)
    if dur is not None and not 10 <= dur <= 365 * 86400:
        await msg.reply_text("مدت سکوت نامعتبر است (حداقل ۱۰ ثانیه، حداکثر یک سال).")
        return
    tg = await m.ctx_target(update, context, d, targs)
    if not tg:
        return
    d["muted"][str(tg.id)] = time.time() + dur if dur else 0
    save()
    extra = f"به مدت {fmt_dur(dur)}" if dur else "همیشگی"
    await send_rich(
        context.bot, msg.chat_id,
        f"🔇 سکوت {extra}\n{batch1.user_block(d, tg.id, True)}",
        f"🔇 سکوت {extra}\n{batch1.user_block(d, tg.id, False)}",
    )


def base_price(days):
    return dict(shop.PLANS).get(days)


def festival_pct():
    f = G.get("festival")
    return f["percent"] if f and f["until"] > time.time() else 0


def valid_code(info, uid, typ):
    if not info or info["type"] != typ:
        return False
    if info.get("exp") and info["exp"] < time.time():
        return False
    if info.get("max") and len(info["used"]) >= info["max"]:
        return False
    return uid not in info["used"]


def user_code(uid):
    code = G["user_codes"].get(str(uid))
    info = G["codes"].get(code) if code else None
    if valid_code(info, uid, "discount"):
        return code, info
    G["user_codes"].pop(str(uid), None)
    return None, None


def price_for(uid, days):
    base = base_price(days)
    if base is None:
        return None, 0, None
    pct = festival_pct()
    code, info = user_code(uid)
    if info:
        pct = max(pct, info["percent"])
    price = base if base == 0 else max(1, round(base * (100 - pct) / 100))
    return price, pct, code


def plans_text_user(uid):
    text = "💎 نرخ اشتراک\n\n"
    f = G.get("festival")
    if f and f["until"] > time.time():
        text += f"🎉 جشنواره: {shop.fa(f['percent'])}٪ تخفیف تا {shop.fmt_ts(f['until'])}\n"
    code, info = user_code(uid)
    if info:
        text += f"🎟 کد تخفیف {code} اعمال شده ({shop.fa(info['percent'])}٪)\n"
    return text + "\nپلن موردنظر خود را انتخاب کنید:"


def plans_kb_user(uid):
    rows = []
    for p in G["plans"]:
        price, pct, _ = price_for(uid, p["days"])
        if p["stars"] == 0:
            lab = f"🎁 تست رایگان — {shop.fa(p['days'])} روز"
        elif pct:
            lab = f"{shop.fa(p['days'])} روز — {shop.stars_label(price)} 🔥 ({shop.fa(pct)}٪ تخفیف)"
        else:
            lab = f"{shop.fa(p['days'])} روز — {shop.stars_label(p['stars'])}"
        rows.append([b(lab, f"m:buy:{p['days']}")])
    rows.append([b("🎟 کد تخفیف / هدیه", "m:code")])
    rows.append([b("◄ بازگشت", "m:menu")])
    return Markup(rows)


async def send_plan_invoice(context, chat_id, uid, days, stars):
    price, pct, code = price_for(uid, days)
    if price is None:
        return
    G["pending_price"][str(uid)] = {"days": days, "price": price, "code": code, "ts": time.time()}
    save()
    extra = {}
    if shop.INVOICE_PHOTO:
        extra = {"photo_url": shop.INVOICE_PHOTO, "photo_width": 512, "photo_height": 512}
    desc = f"فعال‌سازی ربات برای یک گروه به مدت {shop.fa(days)} روز"
    if pct:
        desc += f"\n🔥 {shop.fa(pct)}٪ تخفیف اعمال شد"
    try:
        await context.bot.send_invoice(
            chat_id, f"اشتراک {shop.fa(days)} روزه {m.BOT_NAME}", desc, f"sub:{uid}:{days}",
            currency="XTR", prices=[LabeledPrice(f"اشتراک {shop.fa(days)} روزه", price)], **extra,
        )
    except Exception as e:
        logging.warning("invoice failed: %s", e)
        await context.bot.send_message(chat_id, "⚠️ ارسال فاکتور پرداخت ممکن نشد. کمی بعد دوباره تلاش کنید.")
        await notify_owner(context, f"⚠️ ارسال فاکتور برای {uid} ناموفق بود:\n{e}")


async def pre_checkout(update, context):
    q = update.pre_checkout_query
    payload = q.invoice_payload or ""
    ok = q.currency == "XTR" and (payload.startswith("sub:") or payload.startswith("test:"))
    if ok and payload.startswith("sub:"):
        try:
            p = payload.split(":")
            uid, days = int(p[1]), int(p[2])
            allowed = set()
            if base_price(days):
                allowed.add(base_price(days))
            pend = G["pending_price"].get(str(uid))
            if pend and pend["days"] == days and time.time() - pend["ts"] < 7200:
                allowed.add(pend["price"])
            ok = uid == q.from_user.id and q.total_amount in allowed
        except Exception:
            ok = False
    await q.answer(ok=ok, error_message=None if ok else "پرداخت نامعتبر است.")


async def reward_referrer(context, user):
    refs = G["refs"]
    ref = refs["by"].get(str(user.id))
    if not ref or user.id in refs["rewarded"]:
        return
    refs["rewarded"].append(user.id)
    days = int(G.get("ref_days", 3))
    if days > 0:
        shop.activate(int(ref), days, 0, f"ref:{user.id}")
        try:
            await context.bot.send_message(
                int(ref), f"🎁 دوستت از لینک تو خرید کرد! {shop.fa(days)} روز اشتراک هدیه گرفتی."
            )
        except Exception:
            pass
    save()


async def on_paid(update, context):
    msg, user = update.effective_message, update.effective_user
    sp = msg.successful_payment
    is_sub = bool(sp and user and (sp.invoice_payload or "").startswith("sub:"))
    pend = None
    async with PAY_LOCK:
        swapped = None
        if is_sub:
            try:
                days = int(sp.invoice_payload.split(":")[2])
                pend = G["pending_price"].get(str(user.id))
                if pend and pend["days"] == days and sp.total_amount == pend["price"] and sp.total_amount != base_price(days):
                    swapped = list(shop.PLANS)
                    shop.PLANS[:] = [(d_, sp.total_amount if d_ == days else s_) for d_, s_ in swapped]
            except Exception:
                pend = None
        try:
            await _old_on_paid(update, context)
        finally:
            if swapped is not None:
                shop.PLANS[:] = swapped
    if is_sub and any(p.get("charge") == sp.telegram_payment_charge_id and not p.get("flag") for p in G["payments"]):
        if pend and pend.get("code"):
            info = G["codes"].get(pend["code"])
            if info and user.id not in info["used"]:
                info["used"].append(user.id)
            G["user_codes"].pop(str(user.id), None)
        G["pending_price"].pop(str(user.id), None)
        await reward_referrer(context, user)
        save()


def activate(uid, days, stars, charge):
    old = G["subs"].get(str(uid))
    keep = list(old["groups"]) if old and old.get("groups") and not old.get("left") else []
    s = _old_activate(uid, days, stars, charge)
    for k in ("n3", "grace", "left"):
        s.pop(k, None)
    for g in keep:
        if g not in s["groups"]:
            s["groups"].append(g)
    save()
    return s


async def sub_watcher(app):
    while True:
        await asyncio.sleep(60)
        try:
            now = time.time()
            grace = int(G.get("grace_days", 2)) * 86400
            renew = Markup([[b("🔄 تمدید اشتراک", "m:plans")]])
            for uid, s in list(G["subs"].items()):
                left = s["exp"] - now
                if left > 0:
                    if left < 3 * 86400 and not s.get("n3"):
                        s["n3"] = True
                        save()
                        try:
                            await app.bot.send_message(int(uid), "⏰ اشتراک شما کمتر از ۳ روز دیگر تمام می‌شود.", reply_markup=renew)
                        except Exception:
                            pass
                    if left < 86400 and not s.get("notified"):
                        s["notified"] = True
                        save()
                        try:
                            await app.bot.send_message(int(uid), "⏰ اشتراک شما کمتر از ۲۴ ساعت دیگر تمام می‌شود.", reply_markup=renew)
                        except Exception:
                            pass
                    continue
                if s.get("left"):
                    continue
                if not s.get("grace"):
                    s["grace"] = True
                    save()
                    if grace > 0:
                        text = f"⛔ اشتراک شما تمام شد. تا {shop.fa(int(grace // 86400))} روز دیگر فرصت تمدید دارید؛ بعد از آن ربات از گروه‌ها خارج می‌شود."
                        for gid in s["groups"]:
                            try:
                                await app.bot.send_message(int(gid), text)
                            except Exception:
                                pass
                        try:
                            await app.bot.send_message(int(uid), text, reply_markup=renew)
                        except Exception:
                            pass
                if now >= s["exp"] + grace:
                    for gid in list(s["groups"]):
                        if gid in G["allow"]:
                            G["allow"].remove(gid)
                        try:
                            await app.bot.send_message(int(gid), "⛔ اشتراک این گروه به پایان رسید. برای تمدید به پیوی ربات مراجعه کنید.")
                            await app.bot.leave_chat(int(gid))
                        except Exception:
                            pass
                    s["groups"] = []
                    s["left"] = True
                    s["expired"] = True
                    save()
                    try:
                        await app.bot.send_message(int(uid), "👋 ربات از گروه‌های شما خارج شد. برای بازگشت، اشتراک جدید تهیه کنید.", reply_markup=renew)
                    except Exception:
                        pass
        except Exception as e:
            logging.warning("sub watcher: %s", e)


def menu(uid):
    text, kb = _old_menu(uid)
    rows = [list(r) for r in kb.inline_keyboard]
    rows.append([b("🎁 دعوت دوستان", "m:ref"), b("🎟 کد تخفیف / هدیه", "m:code")])
    return text, Markup(rows)


async def on_shop(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    uid = q.from_user.id
    if act == "plans":
        await safe_answer(q)
        await show_pv(q, context, plans_text_user(uid), plans_kb_user(uid))
    elif act == "code":
        await safe_answer(q)
        context.user_data["await"] = {"step": "code_in"}
        await context.bot.send_message(q.message.chat_id, "🎟 کد تخفیف یا کد هدیه را بفرستید.\n(برای لغو: /cancel)")
    elif act == "ref":
        await safe_answer(q)
        n = sum(1 for u, r in G["refs"]["by"].items() if r == uid and int(u) in G["refs"]["rewarded"])
        days = int(G.get("ref_days", 3))
        text = (
            f"🎁 دعوت دوستان\n\nلینک اختصاصی شما:\n{shop.BOT_LINK}?start=ref_{uid}\n\n"
            f"هر دوستی که با این لینک وارد شود و اشتراک بخرد، {shop.fa(days)} روز اشتراک هدیه می‌گیرید.\n"
            f"تاکنون: {shop.fa(n)} دعوت موفق"
        )
        await show_pv(q, context, text, Markup([[b("◄ بازگشت", "m:menu")]]))
    else:
        await _old_on_shop(update, context)


shop.activate = activate
shop.send_plan_invoice = send_plan_invoice
shop.pre_checkout = pre_checkout
shop.on_paid = on_paid
shop.on_shop = on_shop
shop.sub_watcher = sub_watcher
shop.menu = menu
m.COMMANDS["mute"] = (c_mute, 1)


#END
_old_handle_pv = m.handle_pv
_old_pv_state = m.pv_state
_old_on_owner = m.on_owner
_old_owner_kb = m.owner_kb

NEW_ACTS = {"sa", "cl", "cg", "cd", "cx", "fe", "fes", "fex", "ta", "tau", "tbcy", "ex", "rd", "gd", "as"}
OWNER_NEW = {"newgift", "newcode", "festival", "addassistant", "delassistant", "export", "codes"}


def rich(h, p):
    return (batch1.HTML_MARK + h) if batch1.use_html() else p


def make_gifts(text):
    t_ = text.translate(FA_DIGITS).split()
    if not t_ or not t_[0].isdigit():
        return None
    days = int(t_[0])
    count = int(t_[1]) if len(t_) > 1 and t_[1].isdigit() else 1
    if not 1 <= days <= 365 or not 1 <= count <= 50:
        return None
    out = []
    for _ in range(count):
        while True:
            code = "GIFT-" + secrets.token_hex(3).upper()
            if code not in G["codes"]:
                break
        G["codes"][code] = {"type": "gift", "days": days, "max": 1, "used": [], "exp": 0}
        out.append(code)
    save()
    return out


def make_discount(text):
    t_ = text.translate(FA_DIGITS).split()
    if len(t_) < 2 or not t_[1].isdigit():
        return None
    code = t_[0].upper()
    pct = int(t_[1])
    mx = int(t_[2]) if len(t_) > 2 and t_[2].isdigit() else 0
    vd = int(t_[3]) if len(t_) > 3 and t_[3].isdigit() else 0
    if not re.fullmatch(r"[A-Z0-9_\-]{3,20}", code) or code in G["codes"] or not 1 <= pct <= 95:
        return None
    G["codes"][code] = {"type": "discount", "percent": pct, "max": mx, "used": [], "exp": time.time() + vd * 86400 if vd else 0}
    save()
    return code


def set_festival(text):
    t_ = text.translate(FA_DIGITS).split()
    if t_ and t_[0].lower() in ("off", "خاموش"):
        G["festival"] = None
        save()
        return "✅ جشنواره خاموش شد."
    if len(t_) < 2 or not t_[0].isdigit() or not t_[1].isdigit():
        return None
    pct, days = int(t_[0]), int(t_[1])
    if not 1 <= pct <= 95 or not 1 <= days <= 90:
        return None
    G["festival"] = {"percent": pct, "until": time.time() + days * 86400}
    save()
    return f"✅ جشنواره‌ی {pct}٪ تا {shop.fmt_ts(G['festival']['until'])} فعال شد."


def audience(kind):
    now = time.time()
    subs = G["subs"]
    if kind == "active":
        return [int(u) for u, s in subs.items() if s["exp"] > now]
    if kind == "expired":
        return [int(u) for u, s in subs.items() if s["exp"] <= now]
    paid = {p["uid"] for p in G["payments"] if p.get("stars")}
    if kind == "trial":
        return [u for u in G.get("trials", []) if u not in paid]
    if kind == "buyers":
        return sorted(paid)
    return list(G["users"])


def codes_text():
    h, p = [], []
    for code, c in G["codes"].items():
        what = f"هدیه {c['days']} روز" if c["type"] == "gift" else f"تخفیف {c['percent']}٪"
        uses = f"{len(c['used'])}/{c['max']}" if c.get("max") else f"{len(c['used'])}/∞"
        exp = f" | تا {shop.fmt_ts(c['exp'])}" if c.get("exp") else ""
        h.append(f"<code>{esc(code)}</code> — {what} — استفاده: {uses}{exp}")
        p.append(f"{code} — {what} — استفاده: {uses}{exp}")
    head = "🎟 کدهای هدیه و تخفیف\n\n"
    tail = "\nبرای حذف، دکمه‌ی کد را بزنید."
    return rich(head + ("\n".join(h) or "کدی وجود ندارد.") + tail, head + ("\n".join(p) or "کدی وجود ندارد.") + tail)


def esc(s):
    return batch1.esc(s)


def sales_text():
    f = G.get("festival")
    fest = f"{f['percent']}٪ تا {shop.fmt_ts(f['until'])}" if f and f["until"] > time.time() else "خاموش"
    return (
        "🛍 فروش پیشرفته\n\n"
        f"🎉 جشنواره: {fest}\n🎟 کدها: {len(G['codes'])}\n"
        f"🎁 جایزه‌ی دعوت: {G['ref_days']} روز\n⏳ مهلت تمدید: {G['grace_days']} روز\n"
        f"👥 دستیارهای فروش: {len(G['assistants'])}"
    )


def sales_kb():
    return Markup([
        [b("🎟 کدهای هدیه و تخفیف", "o:cl"), b("🎉 جشنواره", "o:fe")],
        [b("📢 پیام هدفمند", "o:ta"), b("📤 خروجی مشتری‌ها", "o:ex")],
        [b("➖", "o:rd:-"), b(f"🎁 جایزه‌ی دعوت: {G['ref_days']} روز", "o:rd:="), b("➕", "o:rd:+")],
        [b("➖", "o:gd:-"), b(f"⏳ مهلت تمدید: {G['grace_days']} روز", "o:gd:="), b("➕", "o:gd:+")],
        [b("👥 دستیارهای فروش", "o:as")],
        [b("◄ بازگشت", "o:main")],
    ])


async def export_customers(bot):
    now = time.time()
    rows = [["user_id", "username", "name", "status", "expires", "total_stars", "purchases", "groups"]]
    ids = {int(u) for u in G["subs"]} | {p["uid"] for p in G["payments"]} | set(G.get("trials", []))
    for uid in sorted(ids):
        s = G["subs"].get(str(uid))
        pays = [p for p in G["payments"] if p.get("uid") == uid and p.get("stars")]
        info = G.get("people", {}).get(str(uid), {})
        rows.append([
            uid, info.get("username", ""), info.get("name", ""), "active" if s and s["exp"] > now else "inactive",
            shop.fmt_ts(s["exp"]) if s else "", sum(p["stars"] for p in pays), len(pays), len(s["groups"]) if s else 0,
        ])
    out = io.StringIO()
    csv.writer(out).writerows(rows)
    bio = io.BytesIO(("\ufeff" + out.getvalue()).encode("utf-8"))
    await bot.send_document(OWNER_ID, bio, filename="customers.csv", caption=f"📤 {len(rows) - 1} مشتری")


async def owner_new(update, context, cmd, rest, args):
    msg = update.effective_message
    if cmd == "newgift":
        codes = make_gifts(rest)
        if not codes:
            await msg.reply_text("مثال: /newgift 30 5  (۵ کد هدیه‌ی ۳۰ روزه)")
            return
        await send_rich(context.bot, msg.chat_id, "🎁 کدهای ساخته‌شده:\n" + "\n".join(f"<code>{c}</code>" for c in codes),
                        "🎁 کدهای ساخته‌شده:\n" + "\n".join(codes))
    elif cmd == "newcode":
        code = make_discount(rest)
        await msg.reply_text(f"✅ کد {code} ساخته شد." if code else "مثال: /newcode OFF20 20 50 7\n(کد، درصد، تعداد استفاده، روز اعتبار؛ دو آخری اختیاری)")
    elif cmd == "festival":
        await msg.reply_text(set_festival(rest) or "مثال: /festival 20 3  (۲۰٪ برای ۳ روز) یا /festival off")
    elif cmd in ("addassistant", "delassistant"):
        if not args or not args[0].isdigit():
            await msg.reply_text("مثال: /addassistant 123456789")
            return
        uid = int(args[0])
        if cmd == "addassistant" and uid not in G["assistants"]:
            G["assistants"].append(uid)
        elif cmd == "delassistant" and uid in G["assistants"]:
            G["assistants"].remove(uid)
        save()
        await msg.reply_text("✅ انجام شد.")
    elif cmd == "export":
        try:
            await export_customers(context.bot)
        except Exception as e:
            await msg.reply_text(f"❌ ارسال فایل ممکن نشد: {e}")
    elif cmd == "codes":
        await msg.reply_text(codes_text().replace(batch1.HTML_MARK, ""), parse_mode="HTML" if batch1.use_html() else None)


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        args = rest.split()
        if cmd == "start" and user.id != OWNER_ID and rest.startswith("ref_") and user.id not in G["users"]:
            ref = rest[4:]
            if ref.isdigit() and int(ref) != user.id:
                G["refs"]["by"][str(user.id)] = int(ref)
                save()
        if user.id == OWNER_ID and cmd in OWNER_NEW:
            await owner_new(update, context, cmd, rest, args)
            return
        if user.id in G["assistants"] and cmd in ("grant", "subs"):
            if cmd == "grant":
                if len(args) < 2 or not args[0].isdigit() or not args[1].isdigit():
                    await msg.reply_text("مثال: /grant آیدی_کاربر تعداد_روز")
                else:
                    s = shop.activate(int(args[0]), int(args[1]), 0, "grant")
                    await msg.reply_text(f"✅ اشتراک تا {shop.fmt_ts(s['exp'])} فعال شد.")
                    await notify_owner(context, f"👥 دستیار {user.id} اشتراک {args[1]} روزه به {args[0]} داد.")
                    try:
                        await context.bot.send_message(
                            int(args[0]), "✅ اشتراک شما فعال شد.",
                            reply_markup=Markup([[Btn("➕ افزودن ربات به گروه", url=ADD_LINK)]]),
                        )
                    except Exception:
                        pass
            else:
                now = time.time()
                lines = [f"{u} | {'فعال' if s['exp'] > now else 'منقضی'} | تا {shop.fmt_ts(s['exp'])}" for u, s in G["subs"].items()]
                await msg.reply_text("📋 اشتراک‌ها\n\n" + ("\n".join(lines[:60]) or "ندارد"))
            return
    await _old_handle_pv(update, context)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if not st or msg is None or not msg.text:
        return await _old_pv_state(update, context)
    text = msg.text.strip()
    step = st.get("step")
    if step == "code_in":
        ud.pop("await", None)
        if text.lower() in ("/cancel", "لغو"):
            await msg.reply_text("لغو شد.")
            return True
        if text.startswith("/"):
            return False
        code = text.upper()
        info = G["codes"].get(code)
        if info and info["type"] == "gift" and valid_code(info, user.id, "gift"):
            info["used"].append(user.id)
            shop.activate(user.id, info["days"], 0, f"gift:{code}")
            save()
            await msg.reply_text(f"🎁 کد هدیه فعال شد! {shop.fa(info['days'])} روز اشتراک گرفتید.")
            s = shop.get_sub(user.id)
            if s and len(s["groups"]) < shop.MAX_GROUPS:
                await panel2.ask_group(context, msg.chat_id)
        elif info and info["type"] == "discount" and valid_code(info, user.id, "discount"):
            G["user_codes"][str(user.id)] = code
            save()
            await msg.reply_text(f"✅ کد تخفیف اعمال شد ({shop.fa(info['percent'])}٪).", reply_markup=plans_kb_user(user.id))
        else:
            await msg.reply_text("❌ کد نامعتبر است، قبلاً استفاده شده یا منقضی شده.")
        return True
    if user.id != OWNER_ID or step not in ("gift_new", "code_new", "fest_new", "tbc_text"):
        return await _old_pv_state(update, context)
    back = Markup([[b("◄ فروش پیشرفته", "o:sa")]])
    if text.lower() in ("/cancel", "لغو"):
        ud.pop("await", None)
        await msg.reply_text("لغو شد.", reply_markup=back)
        return True
    if step == "gift_new":
        codes = make_gifts(text)
        if not codes:
            await msg.reply_text("مثال: 30 5  (۵ کد هدیه‌ی ۳۰ روزه)")
            return True
        ud.pop("await", None)
        await send_rich(context.bot, msg.chat_id, "🎁 کدهای ساخته‌شده:\n" + "\n".join(f"<code>{c}</code>" for c in codes),
                        "🎁 کدهای ساخته‌شده:\n" + "\n".join(codes))
    elif step == "code_new":
        code = make_discount(text)
        if not code:
            await msg.reply_text("مثال: OFF20 20 50 7\n(کد، درصد، تعداد استفاده، روز اعتبار؛ دو آخری اختیاری)")
            return True
        ud.pop("await", None)
        await msg.reply_text(f"✅ کد {code} ساخته شد.", reply_markup=back)
    elif step == "fest_new":
        res = set_festival(text)
        if not res:
            await msg.reply_text("مثال: 20 3  (۲۰٪ برای ۳ روز)")
            return True
        ud.pop("await", None)
        await msg.reply_text(res, reply_markup=back)
    else:
        ids = audience(st["kind"])
        ud.pop("await", None)
        ud["tbc"] = (ids, text)
        await msg.reply_text(
            f"پیش‌نمایش:\n\n{text}\n\nارسال به {len(ids)} نفر؟",
            reply_markup=Markup([[b("✅ ارسال", "o:tbcy")], [b("❌ لغو", "o:sa")]]),
        )
    return True


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(3, [b("🛍 فروش پیشرفته", "o:sa")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or act not in NEW_ACTS:
        return await _old_on_owner(update, context)
    a = parts[2:]
    await safe_answer(q)
    ud, chat_id = context.user_data, q.message.chat_id
    back = Markup([[b("◄ بازگشت", "o:sa")]])

    async def ask(state, prompt):
        ud["await"] = state
        await context.bot.send_message(chat_id, prompt + "\n(برای لغو: /cancel)")

    if act == "sa":
        await show_pv(q, context, sales_text(), sales_kb())
    elif act == "cl":
        rows = [[b(f"🗑 {c}", f"o:cx:{c}")] for c in list(G["codes"])[:20]]
        rows.append([b("➕ کد هدیه", "o:cg"), b("➕ کد تخفیف", "o:cd")])
        rows.append([b("◄ بازگشت", "o:sa")])
        await show_pv2(q, context, codes_text(), Markup(rows))
    elif act == "cg":
        await ask({"step": "gift_new"}, "تعداد روز و تعداد کد را بفرستید؛ مثال:\n30 5\n(۵ کد هدیه‌ی ۳۰ روزه)")
    elif act == "cd":
        await ask({"step": "code_new"}, "کد، درصد، تعداد استفاده و روز اعتبار را بفرستید؛ مثال:\nOFF20 20 50 7\n(دو آخری اختیاری؛ ۰ یعنی نامحدود)")
    elif act == "cx":
        G["codes"].pop(a[0], None)
        save()
        rows = [[b(f"🗑 {c}", f"o:cx:{c}")] for c in list(G["codes"])[:20]]
        rows.append([b("➕ کد هدیه", "o:cg"), b("➕ کد تخفیف", "o:cd")])
        rows.append([b("◄ بازگشت", "o:sa")])
        await show_pv2(q, context, codes_text(), Markup(rows))
    elif act == "fe":
        f = G.get("festival")
        on = f and f["until"] > time.time()
        text = f"🎉 جشنواره\n\n{('فعال: ' + str(f['percent']) + '٪ تا ' + shop.fmt_ts(f['until'])) if on else 'خاموش'}"
        rows = [[b("▶️ شروع جشنواره", "o:fes")]]
        if on:
            rows.append([b("⏹ پایان جشنواره", "o:fex")])
        rows.append([b("◄ بازگشت", "o:sa")])
        await show_pv(q, context, text, Markup(rows))
    elif act == "fes":
        await ask({"step": "fest_new"}, "درصد تخفیف و تعداد روز را بفرستید؛ مثال:\n20 3\n(۲۰٪ تخفیف برای ۳ روز)")
    elif act == "fex":
        G["festival"] = None
        save()
        await show_pv(q, context, sales_text(), sales_kb())
    elif act == "ta":
        labels = [("active", "✅ اشتراک‌های فعال"), ("expired", "⌛ منقضی‌شده‌ها"), ("trial", "🎁 فقط تست‌گرفته‌ها"),
                  ("buyers", "💰 همه‌ی خریدارها"), ("all", "👤 همه‌ی کاربران پیوی")]
        rows = [[b(f"{n} ({len(audience(k))})", f"o:tau:{k}")] for k, n in labels]
        rows.append([b("◄ بازگشت", "o:sa")])
        await show_pv(q, context, "📢 پیام هدفمند\n\nمخاطب را انتخاب کنید:", Markup(rows))
    elif act == "tau":
        await ask({"step": "tbc_text", "kind": a[0]}, "متن پیام را بفرستید:")
    elif act == "tbcy":
        ids, text = ud.pop("tbc", ([], ""))
        if ids and text:
            spawn(m.broadcast(context, ids, text))
            await show_pv(q, context, "⏳ ارسال شروع شد؛ نتیجه را برایتان می‌فرستم.", back)
    elif act == "ex":
        try:
            await export_customers(context.bot)
        except Exception as e:
            await context.bot.send_message(chat_id, f"❌ ارسال فایل ممکن نشد: {e}")
    elif act in ("rd", "gd"):
        key, lo, hi = ("ref_days", 0, 30) if act == "rd" else ("grace_days", 0, 14)
        if a and a[0] in "+-":
            G[key] = max(lo, min(hi, int(G[key]) + (1 if a[0] == "+" else -1)))
            save()
        await show_pv(q, context, sales_text(), sales_kb())
    elif act == "as":
        text = ("👥 دستیارهای فروش\n\nلیست: " + (", ".join(map(str, G["assistants"])) or "ندارد")
                + "\n\nافزودن: /addassistant آیدی_عددی\nحذف: /delassistant آیدی_عددی\n"
                "دستیار فقط می‌تواند در پیوی ربات /grant آیدی روز بزند و لیست اشتراک‌ها را ببیند؛ مبلغ‌ها را نمی‌بیند.")
        await show_pv(q, context, text, back)


for _mod in (m, finder, batch1):
    _mod.owner_kb = owner_kb
import owner2 as _o2, btnfix as _bf, panel as _pn, fixes as _fx
for _mod in (_o2, _bf, _pn, _fx):
    _mod.owner_kb = owner_kb
m.handle_pv = handle_pv
m.pv_state = pv_state
m.on_owner = on_owner

if __name__ == "__main__":
    m.main()


#END
