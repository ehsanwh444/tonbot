import shop
import owner2
import btnfix
import main as m
from main import *
from telegram import LabeledPrice

ORIG_WELCOME = shop.WELCOME
PLANS_TEXT = "💎 نرخ اشتراک\n\nپلن موردنظر خود را انتخاب کنید:"

G.setdefault("plans", [{"days": d, "stars": s} for d, s in shop.PLANS])
G.setdefault("trials", [])
G.setdefault("subs", {})
G.setdefault("payments", [])
G.setdefault("allow", [])

_old_on_owner = m.on_owner
_old_pv_state = m.pv_state
_old_on_shop = shop.on_shop


def sync():
    shop.PLANS[:] = [(p["days"], p["stars"]) for p in G["plans"]]
    save()


def apply_settings():
    if G.get("shop_welcome"):
        shop.WELCOME = G["shop_welcome"]
    shop.MAX_GROUPS = int(G.get("max_groups", shop.MAX_GROUPS))
    shop.INVOICE_PHOTO = G.get("invoice_photo", shop.INVOICE_PHOTO)
    shop.PLANS[:] = [(p["days"], p["stars"]) for p in G["plans"]]


def plan_label(p):
    if p["stars"] == 0:
        return f"🎁 تست رایگان — {shop.fa(p['days'])} روز"
    return f"{shop.fa(p['days'])} روز — {shop.stars_label(p['stars'])}"


def find_plan(days):
    return next((p for p in G["plans"] if p["days"] == days), None)


def plans_kb():
    rows = [[b(plan_label(p), f"m:buy:{p['days']}")] for p in G["plans"]]
    rows.append([b("◄ بازگشت", "m:menu")])
    return Markup(rows)


def owner_kb():
    return Markup([
        [b("📊 آمار کلی", "o:stats"), b("👥 گروه‌ها", "o:groups")],
        [b("💎 اشتراک و فروش", "o:sh")],
        [b("📢 پیام همگانی", "o:bc"), b("💬 صحبت در یک گروه", "o:talk")],
        [b("💾 بک‌آپ", "o:backup"), b("🚪 خروج از همه‌ی گروه‌ها", "o:lva")],
        [b("🧩 ویرایش همه‌ی دکمه‌ها", "o:all")],
        [b("🔘 دکمه‌های پیوی", "o:pvb"), b("🎛 دکمه‌های پنل گروه", "o:gb")],
        [b("✏️ متن استارت", "o:stext"), b("🚫 بن‌های سراسری", "o:bans")],
        [b(f"⏻ ربات: {'خاموش' if G['off'] else 'روشن'}", "o:power")],
    ])


def shop_text():
    now = time.time()
    active = sum(1 for s in G["subs"].values() if s["exp"] > now)
    total = sum(p.get("stars", 0) for p in G["payments"])
    return (
        "💎 اشتراک و فروش\n\n"
        f"پلن‌ها: {len(G['plans'])}\nاشتراک فعال: {active}\nمجموع استارز دریافتی: {total} ⭐\n"
        f"حداکثر گروه برای هر اشتراک: {shop.MAX_GROUPS}\n"
        f"حالت اختصاصی: {'روشن' if G.get('restrict') else 'خاموش'}\n"
        f"عکس فاکتور: {'تنظیم شده' if shop.INVOICE_PHOTO else 'ندارد'}"
    )


def shop_kb():
    return Markup([
        [b("💰 پلن‌ها و قیمت‌ها", "o:shp"), b("👥 اشتراک‌ها", "o:shs")],
        [b("🧾 پرداخت‌ها", "o:shy"), b("🏠 گروه‌های مجاز", "o:sha")],
        [b("✉️ متن پیام اول", "o:shw"), b("🖼 عکس فاکتور", "o:shi")],
        [b("➖", "o:shm:-"), b(f"حداکثر گروه هر اشتراک: {shop.MAX_GROUPS}", "o:shm:="), b("➕", "o:shm:+")],
        [b(f"🔒 حالت اختصاصی: {'روشن' if G.get('restrict') else 'خاموش'}", "o:shr")],
        [b("🧪 تست پرداخت ۱ استار", "o:shtp")],
        [b("◄ بازگشت", "o:main")],
    ])


def plans_text():
    body = "\n".join(f"{i}. {plan_label(p)}" for i, p in enumerate(G["plans"], 1)) or "پلنی وجود ندارد."
    return f"💰 پلن‌ها و قیمت‌ها\n\nمشتری‌ها همین پلن‌ها را در ربات می‌بینند.\n\n{body}"


def plans_owner_kb():
    rows = [[b(plan_label(p), f"o:shpi:{p['days']}")] for p in G["plans"]]
    rows.append([b("➕ افزودن پلن", "o:shpa"), b("🎁 افزودن تست رایگان", "o:shpt")])
    rows.append([b("◄ بازگشت", "o:sh")])
    return Markup(rows)


async def handle_shop(q, context, act, a):
    ud = context.user_data
    chat_id = q.message.chat_id
    now = time.time()

    async def ask(state, prompt):
        ud["await"] = state
        await context.bot.send_message(chat_id, prompt + "\n(برای لغو: /cancel)")

    async def plans_page():
        await show_pv(q, context, plans_text(), plans_owner_kb())

    async def plan_page(days):
        p = find_plan(days)
        if not p:
            await plans_page()
            return
        text = f"💰 {plan_label(p)}\n\nمدت: {p['days']} روز\nقیمت: {p['stars']} استار" + ("\n(قیمت ۰ یعنی تست رایگان)" if p["stars"] == 0 else "")
        await show_pv(q, context, text, Markup([
            [b("✏️ تغییر قیمت", f"o:shpe:{days}")],
            [b("⬆️", f"o:shpu:{days}"), b("⬇️", f"o:shpv:{days}"), b("🗑 حذف", f"o:shpd:{days}")],
            [b("◄ بازگشت", "o:shp")],
        ]))

    if act == "sh":
        await show_pv(q, context, shop_text(), shop_kb())
    elif act == "shp":
        await plans_page()
    elif act == "shpi":
        await plan_page(int(a[0]))
    elif act == "shpa":
        await ask({"step": "plan_days", "trial": False}, "مدت پلن را به روز بفرستید (مثلاً 30):")
    elif act == "shpt":
        await ask({"step": "plan_days", "trial": True}, "مدت تست رایگان را به روز بفرستید (مثلاً 1):")
    elif act == "shpe":
        await ask({"step": "plan_price", "days": int(a[0])}, "قیمت جدید را به استار بفرستید (مثلاً 4000؛ عدد 0 یعنی رایگان):")
    elif act == "shpd":
        await show_pv(q, context, "🗑 این پلن حذف شود؟", Markup([
            [b("✅ بله، حذف کن", f"o:shpdy:{a[0]}")], [b("❌ نه", f"o:shpi:{a[0]}")],
        ]))
    elif act == "shpdy":
        G["plans"] = [p for p in G["plans"] if p["days"] != int(a[0])]
        sync()
        await plans_page()
    elif act in ("shpu", "shpv"):
        lst = G["plans"]
        i = next((n for n, p in enumerate(lst) if p["days"] == int(a[0])), None)
        j = None if i is None else (i - 1 if act == "shpu" else i + 1)
        if i is not None and 0 <= j < len(lst):
            lst[i], lst[j] = lst[j], lst[i]
            sync()
        await plan_page(int(a[0]))
    elif act == "shs":
        items = sorted(G["subs"].items(), key=lambda x: -x[1]["exp"])[:30]
        rows = []
        for uid, s in items:
            tag = f"{int((s['exp'] - now) // 86400)} روز" if s["exp"] > now else "منقضی"
            rows.append([b(f"{uid} · {tag}", f"o:shsi:{uid}")])
        rows.append([b("🎁 اهدای اشتراک", "o:shsg")])
        rows.append([b("◄ بازگشت", "o:sh")])
        await show_pv(q, context, f"👥 اشتراک‌ها ({len(G['subs'])})", Markup(rows))
    elif act == "shsi":
        s = G["subs"].get(a[0])
        if not s:
            await show_pv(q, context, "اشتراکی پیدا نشد.", Markup([[b("◄ بازگشت", "o:shs")]]))
            return
        glist = "\n".join(f"▸ {DB.get(g, {}).get('title') or g}" for g in s["groups"]) or "▸ ندارد"
        text = (f"👤 کاربر {a[0]}\nوضعیت: {'فعال' if s['exp'] > now else 'منقضی'}\n"
                f"انقضا: {shop.fmt_ts(s['exp'])}\n\nگروه‌ها:\n{glist}")
        await show_pv(q, context, text, Markup([
            [b("⏳ افزودن یا کم کردن روز", f"o:shsa:{a[0]}")],
            [b("🗑 لغو اشتراک", f"o:shsx:{a[0]}")],
            [b("◄ بازگشت", "o:shs")],
        ]))
    elif act == "shsa":
        await ask({"step": "sub_add", "uid": a[0]}, "تعداد روز را بفرستید (برای کم کردن عدد منفی، مثلاً -5):")
    elif act == "shsg":
        await ask({"step": "sub_grant"}, "آیدی کاربر و تعداد روز را بفرستید؛ مثال:\n123456789 30")
    elif act == "shsx":
        await show_pv(q, context, f"🗑 اشتراک کاربر {a[0]} لغو شود؟ (ربات از گروه‌هایش خارج می‌شود)", Markup([
            [b("✅ بله، لغو کن", f"o:shsxy:{a[0]}")], [b("❌ نه", f"o:shsi:{a[0]}")],
        ]))
    elif act == "shsxy":
        s = G["subs"].pop(a[0], None)
        if s:
            for gid in s["groups"]:
                if gid in G["allow"]:
                    G["allow"].remove(gid)
                try:
                    await context.bot.leave_chat(int(gid))
                except Exception:
                    pass
            save()
        await show_pv(q, context, "✅ اشتراک لغو شد.", Markup([[b("◄ اشتراک‌ها", "o:shs")]]))
    elif act == "shy":
        last = G["payments"][-10:][::-1]
        lines = [f"{shop.fmt_ts(p['ts'])} | {p['uid']} | {p.get('days', 0)} روز | {p.get('stars', 0)}⭐" for p in last]
        total = sum(p.get("stars", 0) for p in G["payments"])
        await show_pv(q, context, "🧾 ۱۰ پرداخت آخر\n\n" + ("\n".join(lines) or "پرداختی ثبت نشده است.") + f"\n\nمجموع: {total} ⭐",
                      Markup([[b("◄ بازگشت", "o:sh")]]))
    elif act == "shw":
        await ask({"step": "shop_welcome"}, f"متن فعلی:\n\n{shop.WELCOME}\n\nمتن جدید پیام اول را بفرستید.\nبرای برگشت به متن اصلی بنویسید: پیش‌فرض")
    elif act == "shi":
        await ask({"step": "inv_photo"}, "لینک عکس فاکتور را بفرستید (https://...).\nبرای حذف عکس بنویسید: حذف")
    elif act == "shm":
        if a and a[0] in ("+", "-"):
            n = int(G.get("max_groups", shop.MAX_GROUPS)) + (1 if a[0] == "+" else -1)
            G["max_groups"] = max(1, min(20, n))
            shop.MAX_GROUPS = G["max_groups"]
            save()
        await show_pv(q, context, shop_text(), shop_kb())
    elif act == "shr":
        G["restrict"] = not G.get("restrict")
        save()
        await show_pv(q, context, shop_text(), shop_kb())
    elif act == "sha":
        rows = [[b(f"🗑 {DB.get(g, {}).get('title') or g}", f"o:shad:{g}")] for g in G["allow"][:40]]
        rows.append([b("◄ بازگشت", "o:sh")])
        await show_pv(q, context, "🏠 گروه‌های مجاز\n\nبرای حذف روی گروه بزنید. برای افزودن، داخل گروه با حساب مالک بنویسید: /allow", Markup(rows))
    elif act == "shad":
        if a[0] in G["allow"]:
            G["allow"].remove(a[0])
            save()
        await handle_shop(q, context, "sha", [])
    elif act == "shtp":
        try:
            await context.bot.send_invoice(
                chat_id, "تست پرداخت", "تست پرداخت ۱ استار", "test:1",
                currency="XTR", prices=[LabeledPrice("تست", 1)],
            )
        except Exception as e:
            await context.bot.send_message(chat_id, f"❌ فاکتور ارسال نشد: {e}")


#END
SHOP_STEPS = {"plan_days", "plan_stars", "plan_price", "sub_grant", "sub_add", "shop_welcome", "inv_photo"}


def num(text):
    s = text.strip().translate(FA_DIGITS)
    return int(s) if s.lstrip("-").isdigit() else None


async def give_trial(context, chat_id, uid, plan):
    if str(uid) in G["subs"] or uid in G["trials"]:
        await context.bot.send_message(chat_id, "⛔ شما قبلاً از اشتراک یا تست رایگان استفاده کرده‌اید.")
        return
    G["trials"].append(uid)
    shop.activate(uid, plan["days"], 0, f"trial:{uid}")
    await context.bot.send_message(
        chat_id, f"🎁 تست رایگان {shop.fa(plan['days'])} روزه فعال شد!\n\n{shop.status_text(uid)}",
        reply_markup=shop.status_kb(uid),
    )
    await notify_owner(context, f"🎁 تست رایگان فعال شد برای {uid}")


async def on_shop(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else "menu"
    if act == "plans":
        await safe_answer(q)
        await show_pv(q, context, PLANS_TEXT, plans_kb())
        return
    if act == "buy":
        days = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
        plan = find_plan(days)
        if plan is None:
            await safe_answer(q, "این پلن دیگر موجود نیست.", True)
            return
        if plan["stars"] == 0:
            await safe_answer(q)
            await give_trial(context, q.message.chat_id, q.from_user.id, plan)
            return
    await _old_on_shop(update, context)


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        return await _old_on_owner(update, context)
    parts = (q.data or "").split(":")
    act, a = parts[1], parts[2:]
    if act.startswith("sh"):
        await safe_answer(q)
        await handle_shop(q, context, act, a)
    else:
        await _old_on_owner(update, context)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    ud = context.user_data
    st = ud.get("await")
    if user.id != OWNER_ID or not st or st.get("step") not in SHOP_STEPS or msg is None or not msg.text:
        return await _old_pv_state(update, context)
    text = msg.text.strip()
    back = Markup([[b("◄ پنل اشتراک", "o:sh")]])
    if text.lower() in ("/cancel", "لغو"):
        ud.pop("await", None)
        await msg.reply_text("لغو شد.", reply_markup=back)
        return True
    step, n = st["step"], num(text)
    if step == "plan_days":
        if n is None or not 1 <= n <= 365:
            await msg.reply_text("یک عدد بین ۱ تا ۳۶۵ بفرستید.")
        elif find_plan(n):
            await msg.reply_text("پلنی با این مدت وجود دارد. عدد دیگری بفرستید.")
        elif st.get("trial"):
            G["plans"].append({"days": n, "stars": 0})
            sync()
            ud.pop("await", None)
            await msg.reply_text("✅ تست رایگان اضافه شد.", reply_markup=back)
        else:
            ud["await"] = {"step": "plan_stars", "days": n}
            await msg.reply_text("قیمت را به استار بفرستید (مثلاً 4000):")
    elif step == "plan_stars":
        if n is None or not 0 <= n <= 1000000:
            await msg.reply_text("یک عدد بین ۰ تا ۱۰۰۰۰۰۰ بفرستید.")
        else:
            G["plans"].append({"days": st["days"], "stars": n})
            sync()
            ud.pop("await", None)
            await msg.reply_text("✅ پلن اضافه شد.", reply_markup=back)
    elif step == "plan_price":
        plan = find_plan(st["days"])
        if n is None or not 0 <= n <= 1000000:
            await msg.reply_text("یک عدد بین ۰ تا ۱۰۰۰۰۰۰ بفرستید.")
        else:
            if plan:
                plan["stars"] = n
                sync()
            ud.pop("await", None)
            await msg.reply_text("✅ قیمت عوض شد.", reply_markup=back)
    elif step == "sub_grant":
        p = text.translate(FA_DIGITS).split()
        if len(p) != 2 or not all(x.isdigit() for x in p):
            await msg.reply_text("مثال: 123456789 30")
        else:
            s = shop.activate(int(p[0]), int(p[1]), 0, "grant")
            ud.pop("await", None)
            await msg.reply_text(f"✅ اشتراک تا {shop.fmt_ts(s['exp'])} فعال شد.", reply_markup=back)
            try:
                await context.bot.send_message(
                    int(p[0]), "✅ اشتراک شما فعال شد.",
                    reply_markup=Markup([[Btn("➕ افزودن ربات به گروه", url=ADD_LINK)]]),
                )
            except Exception:
                pass
    elif step == "sub_add":
        s = G["subs"].get(st["uid"])
        if not s or n is None:
            await msg.reply_text("یک عدد بفرستید (مثلاً 7 یا -5).")
        else:
            s["exp"] += n * 86400
            if n > 0:
                s["expired"] = False
                s["notified"] = False
            save()
            ud.pop("await", None)
            await msg.reply_text(f"✅ انقضای جدید: {shop.fmt_ts(s['exp'])}", reply_markup=back)
    elif step == "shop_welcome":
        reset = text.replace("\u200c", "").replace(" ", "") == "پیشفرض"
        if reset:
            G.pop("shop_welcome", None)
            shop.WELCOME = ORIG_WELCOME
        else:
            G["shop_welcome"] = text
            shop.WELCOME = text
        save()
        ud.pop("await", None)
        await msg.reply_text("✅ ثبت شد.", reply_markup=back)
    elif step == "inv_photo":
        if text == "حذف":
            G.pop("invoice_photo", None)
            shop.INVOICE_PHOTO = ""
        else:
            G["invoice_photo"] = text
            shop.INVOICE_PHOTO = text
        save()
        ud.pop("await", None)
        await msg.reply_text("✅ ثبت شد.", reply_markup=back)
    return True


for _mod in (m, owner2, btnfix):
    _mod.owner_kb = owner_kb
m.on_owner = on_owner
m.pv_state = pv_state
shop.plans_kb = plans_kb
shop.on_shop = on_shop
apply_settings()
save()

if __name__ == "__main__":
    m.main()


#END
