
# ==================================================
# GIFTORA MANAGEMENT - BATCH 3
# 7 FEATURES | Persian + English
# ==================================================

import logging
import time
import html

import main as m

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import CallbackQueryHandler, MessageHandler, filters


# ==================================================
# PART 1 - USER NOTES
# یادداشت اختصاصی کاربران
# ==================================================

async def cmd_note(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, [])

    if not target:
        await msg.reply_text("برای ثبت یادداشت، روی پیام کاربر ریپلای کن.")
        return

    note = rest.strip().lstrip("|").strip()

    if not note or len(note) > 1000:
        await msg.reply_text("متن یادداشت را وارد کن (حداکثر ۱۰۰۰ کاراکتر).")
        return

    d.setdefault("b3_user_notes", {})[str(target.id)] = {
        "text": note,
        "by": update.effective_user.id,
        "time": int(time.time()),
    }

    m.save()
    await msg.reply_text(f"📝 یادداشت {m.label(d, target.id)} ذخیره شد.")


async def cmd_notes(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, []) or update.effective_user

    item = d.get("b3_user_notes", {}).get(str(target.id))

    if not item:
        await msg.reply_text("برای این کاربر یادداشتی وجود ندارد.")
        return

    await msg.reply_text(
        f"📝 یادداشت {m.label(d, target.id)}:\n\n"
        f"{item['text']}\n\n"
        f"ثبت‌کننده: {item['by']}"
    )


async def cmd_delnote(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, [])

    if not target:
        await msg.reply_text("روی پیام کاربر ریپلای کن.")
        return

    notes = d.setdefault("b3_user_notes", {})

    if notes.pop(str(target.id), None) is None:
        await msg.reply_text("یادداشتی پیدا نشد.")
        return

    m.save()
    await msg.reply_text("🗑 یادداشت حذف شد.")

#END


# ==================================================
# PART 2 - REPORT BUTTON
# گزارش تخلف
# ==================================================

async def attach_report_button(update, context):
    msg = update.effective_message

    if not msg or not msg.from_user or msg.from_user.is_bot:
        return

    if msg.reply_markup:
        return

    if msg.text and msg.text.startswith("/"):
        return

    try:
        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "🚨 گزارش تخلف",
                callback_data=f"b3:r:{msg.chat_id}:{msg.message_id}"
            )
        ]])

        await msg.edit_reply_markup(reply_markup=keyboard)

    except Exception as e:
        logging.warning("B3 report button unavailable: %s", e)


async def report_callback(q, context, cid, mid):
    if not q.message or q.message.chat_id != cid:
        await q.answer("پیام معتبر نیست.", show_alert=True)
        return

    d = m.chat_db(cid)
    uid = q.from_user.id

    if await m.is_admin(context, cid, uid):
        await q.answer("مدیران نمی‌توانند گزارش ثبت کنند.", show_alert=True)
        return

    reports = d.setdefault("b3_reports", [])

    if any(x.get("mid") == mid and x.get("uid") == uid for x in reports):
        await q.answer("این پیام را قبلاً گزارش کرده‌ای.")
        return

    reports.append({
        "mid": mid,
        "uid": uid,
        "time": int(time.time()),
    })

    if len(reports) > 500:
        del reports[:-500]

    m.save()
    await q.answer("🚨 گزارش ثبت شد.")


async def cmd_reports(update, context, d, cmd, rest, args):
    msg = update.effective_message
    reports = d.get("b3_reports", [])

    if not reports:
        await msg.reply_text("گزارش ثبت‌شده‌ای وجود ندارد.")
        return

    lines = []

    for item in reports[-20:]:
        lines.append(
            f"پیام: {item['mid']} | "
            f"گزارش‌دهنده: {item['uid']}"
        )

    await msg.reply_text(
        "🚨 آخرین گزارش‌های گروه:\n\n" + "\n".join(lines)
    )


async def cmd_clearreports(update, context, d, cmd, rest, args):
    d["b3_reports"] = []
    m.save()
    await update.effective_message.reply_text("گزارش‌ها پاک شدند.")

#END


# ==================================================
# PART 3 - ADMIN PERFORMANCE
# آمار عملکرد مدیران
# ==================================================

_old_on_command = m.on_command


async def tracked_on_command(update, context):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if msg and user and chat and chat.type in m.GROUP_TYPES and msg.text:
        try:
            cmd, rest = m.parse_cmd(msg.text)
            entry = m.COMMANDS.get(cmd)

            if entry and entry[1] >= 1:
                if await m.is_admin(context, chat.id, user.id):
                    d = m.chat_db(chat.id)
                    stats = d.setdefault("b3_admin_actions", {})
                    item = stats.setdefault(str(user.id), {
                        "count": 0,
                        "last": 0,
                    })

                    item["count"] += 1
                    item["last"] = int(time.time())
                    m.save()

        except Exception:
            logging.exception("B3 admin tracking failed")

    await _old_on_command(update, context)


async def cmd_adminreport(update, context, d, cmd, rest, args):
    stats = d.get("b3_admin_actions", {})

    ordered = sorted(
        stats.items(),
        key=lambda x: x[1].get("count", 0),
        reverse=True,
    )[:10]

    if not ordered:
        await update.effective_message.reply_text(
            "هنوز آماری برای مدیران ثبت نشده."
        )
        return

    lines = []

    for i, (uid, data) in enumerate(ordered, 1):
        lines.append(
            f"{i}. {m.label(d, int(uid))}\n"
            f"تعداد دستورات مدیریتی: {data.get('count', 0)}"
        )

    await update.effective_message.reply_text(
        "📊 گزارش عملکرد مدیران\n\n" + "\n\n".join(lines)
        + "\n\nآمار از زمان نصب افزونه محاسبه می‌شود."
    )

#END


# ==================================================
# PART 4 - ACTIVE MEMBERS
# اعضای فعال
# ==================================================

async def cmd_tagactive(update, context, d, cmd, rest, args):
    users = sorted(
        d.get("ustat", {}).items(),
        key=lambda x: x[1].get("m", 0),
        reverse=True,
    )[:10]

    if not users:
        await update.effective_message.reply_text(
            "هنوز آمار فعالیت اعضا ثبت نشده."
        )
        return

    lines = []

    for i, (uid, data) in enumerate(users, 1):
        uid = int(uid)
        name = html.escape(m.label(d, uid))
        count = data.get("m", 0)

        lines.append(
            f'{i}. <a href="tg://user?id={uid}">{name}</a>'
            f" — {count} پیام"
        )

    await update.effective_message.reply_text(
        "🏆 ده عضو فعال گروه\n\n" + "\n".join(lines),
        parse_mode="HTML",
    )

#END


# ==================================================
# PART 5 - RULE ACCEPTANCE
# تأیید قوانین
# ==================================================

_gate_notice = {}


async def cmd_rulesgate(update, context, d, cmd, rest, args):
    value = rest.strip().lower()

    if value in ("روشن", "فعال", "on"):
        d["b3_rules_gate"] = True
        m.save()
        await update.effective_message.reply_text(
            "🔒 تأیید قوانین فعال شد."
        )

    elif value in ("خاموش", "غیرفعال", "off"):
        d["b3_rules_gate"] = False
        m.save()
        await update.effective_message.reply_text(
            "🔓 تأیید قوانین خاموش شد."
        )

    else:
        await update.effective_message.reply_text(
            "قفل قوانین روشن\nقفل قوانین خاموش"
        )


_old_enforce = m.enforce


async def enforce_rules(update, context):
    msg = update.effective_message
    chat = update.effective_chat
    user = update.effective_user

    if (
        msg and chat and user
        and chat.type in m.GROUP_TYPES
        and not user.is_bot
    ):
        d = m.chat_db(chat.id)

        if d.get("b3_rules_gate"):
            accepted = d.setdefault("b3_rules_accepted", [])

            exempt = (
                m.role_has(d, "special", user.id)
                or m.role_has(d, "exempt", user.id)
            )

            admin = await m.is_admin(context, chat.id, user.id)

            if not admin and not exempt and user.id not in accepted:
                try:
                    await msg.delete()
                except Exception:
                    pass

                key = (chat.id, user.id)
                now = time.time()

                if now - _gate_notice.get(key, 0) > 30:
                    _gate_notice[key] = now

                    rules = d.get("rules") or "قوانین گروه ثبت نشده است."

                    keyboard = InlineKeyboardMarkup([[
                        InlineKeyboardButton(
                            "✅ قوانین را پذیرفتم",
                            callback_data=f"b3:a:{chat.id}:{user.id}"
                        )
                    ]])

                    try:
                        await context.bot.send_message(
                            chat.id,
                            f"📜 قوانین گروه:\n\n{rules}\n\n"
                            "برای ارسال پیام، قوانین را تأیید کن.",
                            reply_markup=keyboard,
                        )
                    except Exception:
                        logging.exception("Rules prompt failed")

                return

    await _old_enforce(update, context)


async def rules_callback(q, context, cid, uid):
    if q.from_user.id != uid:
        await q.answer("این دکمه برای شما نیست.", show_alert=True)
        return

    d = m.chat_db(cid)
    accepted = d.setdefault("b3_rules_accepted", [])

    if uid not in accepted:
        accepted.append(uid)
        m.save()

    await q.answer("✅ قوانین تأیید شد.")

    try:
        await q.edit_message_text("✅ قوانین توسط کاربر تأیید شد.")
    except Exception:
        pass

#END


# ==================================================
# PART 6 - GROUP EVENT
# ثبت‌نام در رویداد گروه
# ==================================================

async def cmd_event(update, context, d, cmd, rest, args):
    msg = update.effective_message
    value = rest.strip()

    if value.startswith("شروع"):
        if "|" not in value:
            await msg.reply_text(
                "مثال:\nرویداد شروع | دورهمی گروه"
            )
            return

        title = value.split("|", 1)[1].strip()

        if not title:
            await msg.reply_text("عنوان رویداد را وارد کن.")
            return

        old = d.get("b3_event")

        if old and old.get("active"):
            await msg.reply_text("یک رویداد فعال وجود دارد.")
            return

        d["b3_event"] = {
            "active": True,
            "title": title[:150],
            "members": [],
            "message_id": 0,
        }

        keyboard = InlineKeyboardMarkup([[
            InlineKeyboardButton(
                "🙋 شرکت می‌کنم",
                callback_data=f"b3:e:{msg.chat_id}:0"
            )
        ]])

        sent = await msg.reply_text(
            f"📢 رویداد جدید گروه\n\n"
            f"عنوان: {title}\n\n"
            "برای ثبت‌نام دکمه زیر را بزن.",
            reply_markup=keyboard,
        )

        d["b3_event"]["message_id"] = sent.message_id

        await sent.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(
                    "🙋 شرکت می‌کنم",
                    callback_data=f"b3:e:{msg.chat_id}:{sent.message_id}"
                )
            ]])
        )

        m.save()

    elif value in ("پایان", "end"):
        event = d.get("b3_event")

        if not event or not event.get("active"):
            await msg.reply_text("رویداد فعالی وجود ندارد.")
            return

        event["active"] = False
        count = len(event.get("members", []))
        m.save()

        await msg.reply_text(
            f"📢 ثبت‌نام رویداد پایان یافت.\n"
            f"عنوان: {event['title']}\n"
            f"تعداد شرکت‌کنندگان: {count}"
        )

    else:
        await msg.reply_text(
            "رویداد شروع | عنوان\n"
            "رویداد پایان"
        )


async def event_callback(q, context, cid, mid):
    if not q.message or q.message.chat_id != cid:
        await q.answer("رویداد معتبر نیست.", show_alert=True)
        return

    d = m.chat_db(cid)
    event = d.get("b3_event")

    if (
        not event
        or not event.get("active")
        or event.get("message_id") != mid
    ):
        await q.answer("ثبت‌نام این رویداد بسته شده.", show_alert=True)
        return

    uid = q.from_user.id
    members = event.setdefault("members", [])

    if uid in members:
        await q.answer("قبلاً ثبت‌نام کرده‌ای.")
        return

    members.append(uid)
    m.save()

    await q.answer("🙋 ثبت‌نامت انجام شد!")

#END


# ==================================================
# PART 7 - POINTS AND RANK
# امتیاز و رتبه‌بندی
# ==================================================

async def cmd_points_add(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, [])

    if not target:
        await msg.reply_text("برای امتیاز دادن روی پیام کاربر ریپلای کن.")
        return

    raw = rest.strip().translate(m.FA_DIGITS)

    try:
        amount = int(raw)
    except ValueError:
        await msg.reply_text("مقدار امتیاز باید عدد باشد.")
        return

    if not 1 <= amount <= 1000:
        await msg.reply_text("مقدار باید بین ۱ تا ۱۰۰۰ باشد.")
        return

    points = d.setdefault("b3_points", {})
    key = str(target.id)

    points[key] = points.get(key, 0) + amount
    m.save()

    await msg.reply_text(
        f"⭐ {amount} امتیاز اضافه شد.\n"
        f"مجموع: {points[key]}"
    )


async def cmd_rank(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, []) or update.effective_user

    points = d.get("b3_points", {})
    uid = str(target.id)
    score = points.get(uid, 0)

    ordered = sorted(
        points.items(),
        key=lambda x: x[1],
        reverse=True,
    )

    rank = next(
        (i for i, item in enumerate(ordered, 1) if item[0] == uid),
        0
    )

    await msg.reply_text(
        f"⭐ کاربر: {m.label(d, target.id)}\n"
        f"امتیاز: {score}\n"
        f"رتبه: {rank or 'بدون رتبه'}"
    )


async def cmd_top(update, context, d, cmd, rest, args):
    ordered = sorted(
        d.get("b3_points", {}).items(),
        key=lambda x: x[1],
        reverse=True,
    )[:10]

    if not ordered:
        await update.effective_message.reply_text(
            "هنوز امتیازی ثبت نشده."
        )
        return

    lines = [
        f"{i}. {m.label(d, int(uid))} — ⭐ {score}"
        for i, (uid, score) in enumerate(ordered, 1)
    ]

    await update.effective_message.reply_text(
        "🏆 برترین اعضای گروه\n\n" + "\n".join(lines)
    )

#END


# ==================================================
# PART 8 - CALLBACK ROUTER
# ==================================================

async def b3_callback(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")

    try:
        action = parts[1]

        if action == "r":
            await report_callback(
                q, context, int(parts[2]), int(parts[3])
            )

        elif action == "a":
            await rules_callback(
                q, context, int(parts[2]), int(parts[3])
            )

        elif action == "e":
            await event_callback(
                q, context, int(parts[2]), int(parts[3])
            )

    except Exception:
        logging.exception("B3 callback failed")

        try:
            await q.answer("خطا در اجرای درخواست.", show_alert=True)
        except Exception:
            pass

#END


# ==================================================
# PART 9 - COMMAND REGISTRATION
# ==================================================

m.COMMANDS.update({
    "b3note": (cmd_note, 1),
    "b3notes": (cmd_notes, 1),
    "b3delnote": (cmd_delnote, 1),
    "b3reports": (cmd_reports, 1),
    "b3clearreports": (cmd_clearreports, 1),
    "b3adminreport": (cmd_adminreport, 1),
    "b3tagactive": (cmd_tagactive, 1),
    "b3rulesgate": (cmd_rulesgate, 1),
    "b3event": (cmd_event, 1),
    "b3pointsadd": (cmd_points_add, 1),
    "b3rank": (cmd_rank, 0),
    "b3top": (cmd_top, 0),
})

m.ALIASES.update({
    "یادداشت کاربر": "b3note",
    "مشاهده یادداشت": "b3notes",
    "حذف یادداشت کاربر": "b3delnote",
    "گزارش‌ها": "b3reports",
    "پاکسازی گزارش‌ها": "b3clearreports",
    "گزارش مدیران": "b3adminreport",
    "تگ فعال‌ها": "b3tagactive",
    "اعضای فعال": "b3tagactive",
    "قفل قوانین": "b3rulesgate",
    "رویداد": "b3event",
    "امتیازدهی": "b3pointsadd",
    "امتیاز": "b3rank",
    "رتبه": "b3rank",
    "برترین‌ها": "b3top",

    "note": "b3note",
    "notes": "b3notes",
    "delnote": "b3delnote",
    "reports": "b3reports",
    "adminreport": "b3adminreport",
    "active": "b3tagactive",
    "rulesgate": "b3rulesgate",
    "event": "b3event",
    "points": "b3pointsadd",
    "rank": "b3rank",
    "top": "b3top",
})

m.EXACT_ONLY.update({
    "مشاهده یادداشت",
    "گزارش‌ها",
    "پاکسازی گزارش‌ها",
    "گزارش مدیران",
    "تگ فعال‌ها",
    "اعضای فعال",
    "امتیاز",
    "رتبه",
    "برترین‌ها",
})

m.NEEDS_TARGET.update({
    "b3note",
    "b3delnote",
    "b3pointsadd",
})

m.HELP.setdefault("tools", "")
m.HELP["tools"] += (
    "\n\n🆕 امکانات Batch 3:\n"
    "یادداشت کاربر | متن (با ریپلای)\n"
    "مشاهده یادداشت (با ریپلای)\n"
    "حذف یادداشت کاربر (با ریپلای)\n"
    "گزارش‌ها / پاکسازی گزارش‌ها\n"
    "گزارش مدیران\n"
    "تگ فعال‌ها\n"
    "قفل قوانین روشن / خاموش\n"
    "رویداد شروع | عنوان\n"
    "رویداد پایان\n"
    "امتیازدهی ۱۰ (با ریپلای)\n"
    "رتبه / برترین‌ها"
)

#END


# ==================================================
# PART 10 - REGISTER HANDLERS
# ==================================================

_old_post_init = m.post_init


async def post_init(app):
    await _old_post_init(app)

    app.add_handler(
        CallbackQueryHandler(
            b3_callback,
            pattern=r"^b3:"
        )
    )

    app.add_handler(
        MessageHandler(
            filters.ChatType.GROUPS,
            attach_report_button
        ),
        group=4
    )

    logging.info("Batch 3 handlers registered")


m.on_command = tracked_on_command
m.enforce = enforce_rules
m.post_init = post_init

logging.info("Giftora Batch 3 loaded")

#END
