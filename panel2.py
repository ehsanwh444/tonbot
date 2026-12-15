import panel
import shop
import main as m
from main import *

PROBATION = {}
ASK_TEXT = (
    "🔗 حالا لینک گروهت را بفرست.\n\nمثال:\n@mygroup\nhttps://k.zetser.ir/Giftoragp\n\n(برای لغو: /cancel)"
)

_old_gate = m.gate
_old_on_paid = shop.on_paid
_old_on_shop = shop.on_shop
_old_pv_state = m.pv_state
_old_give_trial = panel.give_trial


def parse_group_ref(text):
    parts_ = text.strip().split()
    s = parts_[0].replace("\u200c", "") if parts_ else ""
    if not s:
        return None, False
    if s.endswith("@") and len(s) > 1 and "/" not in s:
        s = "@" + s[:-1]
    private = False
    if "/" in s:
        segs = [x for x in s.split("?")[0].split("/") if x]
        seg = segs[-1]
        if seg.startswith("+") or (len(segs) > 1 and segs[-2].lower() in ("joinchat", "+")):
            private = True
        ident = seg.lstrip("+")
    else:
        ident = s.lstrip("@")
    if not re.fullmatch(r"[A-Za-z0-9_\-]{3,64}", ident):
        return None, False
    return ident, private


def taken_by_other(gid, uid):
    return any(k != str(uid) and gid in s["groups"] for k, s in G["subs"].items())


def status_text(uid):
    s = shop.get_sub(uid)
    left = max(0, int((s["exp"] - time.time()) // 86400))
    glist = "\n".join(f"▸ {DB.get(g, {}).get('title') or g}" for g in s["groups"]) or "▸ هنوز گروهی ثبت نشده"
    text = (
        f"✅ اشتراک شما فعال است\n\nانقضا: {shop.fmt_ts(s['exp'])}\nباقی‌مانده: {shop.fa(left)} روز\n\n"
        f"گروه‌های فعال ({shop.fa(len(s['groups']))} از {shop.fa(shop.MAX_GROUPS)}):\n{glist}\n\n"
        "برای فعال کردن گروه:\n1️⃣ دکمه‌ی «ثبت گروه» را بزنید و لینک یا @یوزرنیم گروه را بفرستید\n"
        f"2️⃣ ربات ({shop.BOT_LINK}) را داخل گروه اضافه و ادمین کنید"
    )
    if s.get("pending"):
        text += "\n\n⏳ منتظر فعال‌سازی: ربات را داخل گروه اضافه کنید و همان‌جا بنویسید /activate"
    return text


def status_kb(uid):
    s = shop.get_sub(uid)
    rows = []
    if len(s["groups"]) < shop.MAX_GROUPS:
        rows.append([b("🔗 ثبت گروه (با لینک)", "m:reg")])
    rows.append([Btn("➕ افزودن ربات به گروه", url=ADD_LINK)])
    for g in s["groups"]:
        rows.append([b(f"🗑 حذف {DB.get(g, {}).get('title') or g}", f"m:rm:{g}")])
    rows.append([b("🔄 تمدید اشتراک", "m:plans")])
    return Markup(rows)


async def ask_group(context, chat_id):
    context.user_data["await"] = {"step": "group_link"}
    await context.bot.send_message(chat_id, ASK_TEXT)


async def bind_group(context, user, chat, s):
    gid = str(chat.id)
    if gid not in s["groups"]:
        s["groups"].append(gid)
    if gid not in G["allow"]:
        G["allow"].append(gid)
    s.pop("pending", None)
    d = chat_db(chat.id)
    d["title"] = chat.title or d["title"]
    remember(d, user)
    d["roles"]["owners"][str(user.id)] = 0
    save()
    try:
        await context.bot.send_message(
            chat.id,
            f"🔰 {BOT_NAME} با موفقیت فعال شد ✅\n\nمالک گروه: {mention(user)}\n"
            "⚙️ برای دریافت پنل تنظیمات کلمه «پنل» را ارسال نمایید.",
        )
    except Exception as e:
        logging.warning("bind notice failed: %s", e)
    try:
        await context.bot.send_message(user.id, f"✅ گروه «{chat.title}» فعال شد.")
    except Exception:
        pass


async def register_group(update, context, text):
    msg, user = update.effective_message, update.effective_user
    ud = context.user_data
    s = shop.get_sub(user.id)
    if not s:
        ud.pop("await", None)
        await msg.reply_text("⛔ اشتراک فعالی ندارید.")
        return
    if len(s["groups"]) >= shop.MAX_GROUPS:
        ud.pop("await", None)
        await msg.reply_text("به سقف تعداد گروه رسیده‌اید. اول یکی از گروه‌ها را از منوی اشتراک حذف کنید.")
        return
    ident, private = parse_group_ref(text)
    if ident is None:
        await msg.reply_text("لینک معتبر نیست. نمونه: @mygroup یا https://k.zetser.ir/Giftoragp\nدوباره بفرستید (یا /cancel):")
        return
    chat = None
    if not private:
        try:
            chat = await context.bot.get_chat("@" + ident)
        except Exception as e:
            logging.warning("get_chat failed: %s", e)
    if chat is not None:
        if chat.type not in GROUP_TYPES:
            await msg.reply_text("این لینک مربوط به یک گروه نیست. لینک گروه را بفرستید:")
            return
        gid = str(chat.id)
        if gid in s["groups"]:
            ud.pop("await", None)
            await msg.reply_text("این گروه قبلاً برای شما ثبت شده است.")
            return
        if taken_by_other(gid, user.id) or gid in G["allow"]:
            ud.pop("await", None)
            await msg.reply_text("⛔ این گروه قبلاً فعال شده است.")
            return
        in_group = False
        try:
            member = await context.bot.get_chat_member(chat.id, context.bot.id)
            in_group = str(getattr(member.status, "value", member.status)).lower() not in ("left", "kicked")
        except Exception:
            pass
        await bind_group(context, user, chat, s)
        ud.pop("await", None)
        if in_group:
            await msg.reply_text(f"✅ گروه «{chat.title}» فعال شد. ربات را ادمین کنید و کلمه‌ی «پنل» را بفرستید.")
        else:
            await msg.reply_text(
                f"✅ گروه «{chat.title}» ثبت شد.\n\nحالا ربات ({shop.BOT_LINK}) را داخل گروه اضافه و ادمین کنید "
                "(دسترسی حذف پیام و محدود کردن اعضا)."
            )
        return
    s["pending"] = text.strip()[:200]
    save()
    ud.pop("await", None)
    await msg.reply_text(
        "🔎 گروهی با این لینک پیدا نشد (ممکن است خصوصی باشد).\n\nمراحل فعال‌سازی:\n"
        f"1️⃣ ربات ({shop.BOT_LINK}) را داخل گروه اضافه و ادمین کنید\n"
        "2️⃣ همان‌جا بنویسید: /activate\n\nتا ۱۰ دقیقه ربات منتظر می‌ماند.",
        reply_markup=Markup([[Btn("➕ افزودن ربات به گروه", url=ADD_LINK)]]),
    )


async def gate(update, context):
    user, chat, msg = update.effective_user, update.effective_chat, update.effective_message
    if (G.get("restrict") and user is not None and chat is not None and user.id != OWNER_ID
            and chat.type in GROUP_TYPES and str(chat.id) not in G["allow"] and update.message is not None):
        now = time.time()
        s = shop.get_sub(user.id)
        text = (msg.text or "").strip().lower().replace(" ", "").replace("\u200c", "")
        wants = text.split("@")[0] == "/activate" or text == "فعالسازی"
        if s and len(s["groups"]) < shop.MAX_GROUPS and (wants or s.get("pending")):
            await bind_group(context, user, chat, s)
            PROBATION.pop(str(chat.id), None)
        elif any(x.get("pending") and x["exp"] > now for x in G["subs"].values()):
            first = PROBATION.setdefault(str(chat.id), now)
            if now - first < 600:
                raise ApplicationHandlerStop
            PROBATION.pop(str(chat.id), None)
    await _old_gate(update, context)


async def on_paid(update, context):
    await _old_on_paid(update, context)
    msg, user = update.effective_message, update.effective_user
    sp = msg.successful_payment
    if sp is None or (sp.invoice_payload or "").startswith("test:"):
        return
    s = shop.get_sub(user.id)
    if s and len(s["groups"]) < shop.MAX_GROUPS:
        await ask_group(context, msg.chat_id)


async def give_trial(context, chat_id, uid, plan):
    await _old_give_trial(context, chat_id, uid, plan)
    s = shop.get_sub(uid)
    if s and len(s["groups"]) < shop.MAX_GROUPS:
        await ask_group(context, chat_id)


async def on_shop(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    if len(parts) > 1 and parts[1] == "reg":
        await safe_answer(q)
        s = shop.get_sub(q.from_user.id)
        if not s:
            await context.bot.send_message(q.message.chat_id, "⛔ اشتراک فعالی ندارید.")
        elif len(s["groups"]) >= shop.MAX_GROUPS:
            await context.bot.send_message(q.message.chat_id, "به سقف تعداد گروه رسیده‌اید. اول یکی را حذف کنید.")
        else:
            await ask_group(context, q.message.chat_id)
        return
    await _old_on_shop(update, context)


async def pv_state(update, context):
    msg = update.effective_message
    st = context.user_data.get("await")
    if st and st.get("step") == "group_link" and msg is not None and msg.text:
        text = msg.text.strip()
        if text.lower() in ("/cancel", "لغو"):
            context.user_data.pop("await", None)
            await msg.reply_text("لغو شد. هر وقت خواستید از منوی اشتراک «ثبت گروه» را بزنید.")
            return True
        if text.startswith("/"):
            context.user_data.pop("await", None)
            return False
        await register_group(update, context, text)
        return True
    return await _old_pv_state(update, context)


shop.status_text = status_text
shop.status_kb = status_kb
shop.on_paid = on_paid
shop.on_shop = on_shop
panel.give_trial = give_trial
m.gate = gate
m.pv_state = pv_state

if __name__ == "__main__":
    m.main()


#END
