
# ==================================================
# GIFTORA MANAGEMENT - BATCH 3
# 7 NEW FEATURES | Persian + English
# ==================================================

import logging
import random
import time
import html

import main as m

from telegram import InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    CallbackQueryHandler,
    MessageHandler,
    filters,
)


# ==================================================
# PART 1 - USER NOTES
# یادداشت اختصاصی کاربران
# ==================================================

async def cmd_note(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, [])

    if not target:
        await msg.reply_text(
            "برای ثبت یادداشت، روی پیام کاربر ریپلای کن.\n"
            "مثال: یادداشت کاربر | کاربر فعال گروه است"
        )
        return

    note = rest.strip()

    if not note:
        await msg.reply_text("متن یادداشت را بعد از | بنویس.")
        return

    if len(note) > 1000:
        await msg.reply_text("حداکثر طول یادداشت ۱۰۰۰ کاراکتر است.")
        return

    notes = d.setdefault("b3_user_notes", {})
    notes[str(target.id)] = {
        "text": note,
        "by": update.effective_user.id,
        "time": int(time.time()),
    }

    m.save()

    await msg.reply_text(
        f"📝 یادداشت {m.label(d, target.id)} ذخیره شد."
    )


async def cmd_notes(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, []) or update.effective_user

    item = d.setdefault("b3_user_notes", {}).get(str(target.id))

    if not item:
        await msg.reply_text("برای این کاربر یادداشتی ثبت نشده.")
        return

    await msg.reply_text(
        f"📝 یادداشت کاربر: {m.label(d, target.id)}\n\n"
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
        await msg.reply_text("یادداشتی برای این کاربر وجود ندارد.")
        return

    m.save()
    await msg.reply_text("🗑 یادداشت کاربر حذف شد.")


#END


# ==================================================
# PART 2 - REPORT BUTTON
# دکمه گزارش تخلف زیر پیام‌ها
# ==================================================

async def attach_report_button(update, context):
    msg = update.effective_message

    if not msg or not msg.from_user:
        return

    if msg.from_user.is_bot:
        return

    if msg.reply_markup:
        return

    if msg.text and msg.text.startswith("/"):
        return

    try:
        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🚨 گزارش تخلف",
                    callback_data=f"b3:r:{msg.chat_id}:{msg.message_id}"
                )
            ]
        ])

        await msg.edit_reply_markup(reply_markup=keyboard)

    except Exception as e:
        logging.warning("B3 report button: %s", e)


async def report_callback(q, context, cid, mid):
    if q.message.chat_id != cid:
        await q.answer("پیام معتبر نیست.", show_alert=True)
        return

    d = m.chat_db(cid)
    reporter = q.from_user

    if await m.is_admin(context, cid, reporter.id):
        await q.answer(
            "مدیران نیازی به گزارش این پیام ندارند.",
            show_alert=True
        )
        return

    reports = d.setdefault("b3_reports", [])

    duplicate = any(
        x.get("mid") == mid and x.get("uid") == reporter.id
        for x in reports
    )

    if duplicate:
        await q.answer("این پیام را قبلاً گزارش کرده‌ای.")
        return

    reports.append({
        "mid": mid,
        "uid": reporter.id,
        "time": int(time.time()),
    })

    if len(reports) > 500:
        del reports[:-500]

    m.save()

    text = (
        "🚨 گزارش جدید\n\n"
        f"گزارش‌دهنده: {m.label(d, reporter.id)}\n"
        f"آیدی گزارش‌دهنده: {reporter.id}\n"
        f"آیدی پیام: {mid}\n"
        f"گروه: {d.get('title') or cid}"
    )

    try:
        await context.bot.send_message(cid, text)
    except Exception as e:
        logging.warning("B3 report notification: %s", e)

    await q.answer("گزارش ثبت شد. ممنون از اطلاع‌رسانی.")


#END


# ==================================================
# PART 3 - ADMIN PERFORMANCE
# گزارش عملکرد مدیران
# ==================================================

_old_on_command = m.on_command


async def tracked_on_command(update, context):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat

    if (
        msg and user and chat
        and chat.type in m.GROUP_TYPES
        and msg.text
    ):
        try:
            cmd, rest = m.parse_cmd(msg.text)
            entry = m.COMMANDS.get(cmd)

            if entry and entry[1] >= 1:
                if await m.is_admin(context, chat.id, user.id):
                    d = m.chat_db(chat.id)

                    stats = d.setdefault("b3_admin_actions", {})
                    key = str(user.id)

                    item = stats.setdefault(key, {
                        "count": 0,
                        "last": 0,
                    })

                    item["count"] += 1
                    item["last"] = int(time.time())

                    m.save()

        except Exception as e:
            logging.warning("B3 admin tracking: %s", e)

    await _old_on_command(update, context)


async def cmd_adminreport(update, context, d, cmd, rest, args):
    msg = update.effective_message

    stats = d.get("b3_admin_actions", {})

    ordered = sorted(
        stats.items(),
        key=lambda x: x[1].get("count", 0),
        reverse=True,
    )[:10]

    lines = []

    for i, (uid, data) in enumerate(ordered, 1):
        lines.append(
            f"{i}. {m.label(d, int(uid))}\n"
            f"   اقدامات ثبت‌شده: {data.get('count', 0)}"
        )

    await msg.reply_text(
        "📊 گزارش عملکرد مدیران\n\n"
        + (
            "\n\n".join(lines)
            if lines
            else "هنوز اقدامی ثبت نشده است."
        )
        + "\n\n⚠️ این آمار از زمان نصب افزونه ثبت می‌شود."
    )


#END


# ==================================================
# PART 4 - ACTIVE MEMBERS
# تگ اعضای فعال گروه
# ==================================================

async def cmd_tagactive(update, context, d, cmd, rest, args):
    msg = update.effective_message

    users = sorted(
        d.get("ustat", {}).items(),
        key=lambda x: x[1].get("m", 0),
        reverse=True,
    )[:10]

    if not users:
        await msg.reply_text("هنوز آمار فعالیت اعضا ثبت نشده.")
        return

    lines = []

    for i, (uid, data) in enumerate(users, 1):
        uid_int = int(uid)

        name = html.escape(m.label(d, uid_int))
        count = data.get("m", 0)

        lines.append(
            f'{i}. <a href="tg://user?id={uid_int}">{name}</a>'
            f" — {count} پیام"
        )

    text = (
        "🏆 ده عضو فعال گروه\n\n"
        + "\n".join(lines)
    )

    await msg.reply_text(text, parse_mode="HTML")


#END


# ==================================================
# PART 5 - RULE ACCEPTANCE
# تأیید قوانین با دکمه
# ==================================================

_gate_notice = {}


async def cmd_rulesgate(update, context, d, cmd, rest, args):
    msg = update.effective_message
    value = rest.strip().lower()

    if value in ("روشن", "on", "فعال"):
        d["b3_rules_gate"] = True
        m.save()

        await msg.reply_text(
            "🔒 قفل تأیید قوانین فعال شد.\n"
            "اعضایی که قوانین را نپذیرفته‌اند باید ابتدا تأیید کنند."
        )

    elif value in ("خاموش", "off", "غیرفعال"):
        d["b3_rules_gate"] = False
        m.save()

        await msg.reply_text("🔓 قفل تأیید قوانین خاموش شد.")

    else:
        await msg.reply_text(
            "روش استفاده:\n"
            "قفل قوانین روشن\n"
            "قفل قوانین خاموش"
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

            if (
                not admin
                and not exempt
                and user.id not in accepted
            ):
                try:
                    await msg.delete()
                except Exception:
                    pass

                key = (chat.id, user.id)
                now = time.time()

                if now - _gate_notice.get(key, 0) > 30:
                    _gate_notice[key] = now

                    rules = d.get("rules") or "هنوز قوانینی ثبت نشده است."

                    keyboard = InlineKeyboardMarkup([
                        [
                            InlineKeyboardButton(
                                "✅ قوانین را پذیرفتم",
                                callback_data=f"b3:a:{chat.id}:{user.id}"
                            )
                        ]
                    ])

                    try:
                        await context.bot.send_message(
                            chat.id,
                            f"📜 قوانین گروه:\n\n{rules}\n\n"
                            "برای ارسال پیام، قوانین را تأیید کن.",
                            reply_markup=keyboard,
                        )
                    except Exception as e:
                        logging.warning("B3 rules prompt: %s", e)

                return

    await _old_enforce(update, context)


async def rules_callback(q, context, cid, uid):
    if q.from_user.id != uid:
        await q.answer(
            "این دکمه برای شخص دیگری است.",
            show_alert=True
        )
        return

    d = m.chat_db(cid)
    accepted = d.setdefault("b3_rules_accepted", [])

    if uid not in accepted:
        accepted.append(uid)
        m.save()

    await q.answer("✅ قوانین تأیید شد.")

    try:
        await q.edit_message_text(
            "✅ قوانین توسط کاربر تأیید شد."
        )
    except Exception:
        pass


#END


# ==================================================
# PART 6 - FREE GIVEAWAY
# قرعه‌کشی رایگان با دکمه شرکت
# ==================================================

async def cmd_giveaway(update, context, d, cmd, rest, args):
    msg = update.effective_message
    text = rest.strip()

    if text.startswith("شروع"):
        if "|" not in text:
            await msg.reply_text(
                "مثال:\n"
                "قرعه کشی شروع | جایزه مسابقه"
            )
            return

        prize = text.split("|", 1)[1].strip()

        if not prize:
            await msg.reply_text("عنوان جایزه را وارد کن.")
            return

        old = d.get("b3_giveaway")

        if old and old.get("active"):
            await msg.reply_text(
                "یک قرعه‌کشی فعال وجود دارد. ابتدا آن را تمام کن."
            )
            return

        d["b3_giveaway"] = {
            "active": True,
            "prize": prize[:150],
            "entries": [],
            "message_id": 0,
        }

        keyboard = InlineKeyboardMarkup([
            [
                InlineKeyboardButton(
                    "🎁 شرکت در قرعه‌کشی",
                    callback_data=f"b3:g:{msg.chat_id}:0"
                )
            ]
        ])

        sent = await msg.reply_text(
            f"🎉 قرعه‌کشی جدید!\n\n"
            f"🎁 جایزه: {prize}\n\n"
            "شرکت رایگان است. برای شرکت دکمه زیر را بزن.",
            reply_markup=keyboard,
        )

        d["b3_giveaway"]["message_id"] = sent.message_id

        sent.reply_markup.inline_keyboard[0][0].callback_data = (
            f"b3:g:{msg.chat_id}:{sent.message_id}"
        )

        await sent.edit_reply_markup(
            reply_markup=InlineKeyboardMarkup([
                [
                    InlineKeyboardButton(
                        "🎁 شرکت در قرعه‌کشی",
                        callback_data=f"b3:g:{msg.chat_id}:{sent.message_id}"
                    )
                ]
            ])
        )

        m.save()

    elif text in ("پایان", "end"):
        game = d.get("b3_giveaway")

        if not game or not game.get("active"):
            await msg.reply_text("قرعه‌کشی فعالی وجود ندارد.")
            return

        entries = list(set(game.get("entries", [])))
        game["active"] = False

        if entries:
            winner = random.choice(entries)
            winner_name = html.escape(
                m.label(d, winner)
            )

            result = (
                "🏆 قرعه‌کشی تمام شد!\n\n"
                f"🎁 جایزه: {game['prize']}\n"
                f"👑 برنده: {winner_name}\n"
                f"🆔 آیدی: {winner}"
            )
        else:
            result = "قرعه‌کشی بدون شرکت‌کننده تمام شد."

        m.save()
        await msg.reply_text(result)

    else:
        await msg.reply_text(
            "دستورها:\n"
            "قرعه کشی شروع | نام جایزه\n"
            "قرعه کشی پایان"
        )


async def giveaway_callback(q, context, cid, mid):
    if q.message.chat_id != cid:
        await q.answer("قرعه‌کشی معتبر نیست.", show_alert=True)
        return

    d = m.chat_db(cid)
    game = d.get("b3_giveaway")

    if (
        not game
        or not game.get("active")
        or game.get("message_id") != mid
    ):
        await q.answer("این قرعه‌کشی تمام شده است.", show_alert=True)
        return

    uid = q.from_user.id
    entries = game.setdefault("entries", [])

    if uid in entries:
        await q.answer("قبلاً در قرعه‌کشی شرکت کرده‌ای.")
        return

    entries.append(uid)
    m.save()

    await q.answer("🎉 ثبت‌نامت انجام شد!")


#END


# ==================================================
# PART 7 - POINTS AND RANK
# امتیاز و رتبه‌بندی
# ==================================================

async def cmd_points_add(update, context, d, cmd, rest, args):
    msg = update.effective_message
    target = m.resolve_target(msg, d, [])

    if not target:
        await msg.reply_text(
            "روی پیام کاربر ریپلای کن.\n"
            "مثال: امتیازدهی ۱۰"
        )
        return

    raw = rest.strip().translate(m.FA_DIGITS)

    try:
        amount = int(raw)
    except ValueError:
        await msg.reply_text("مقدار امتیاز باید عدد باشد.")
        return

    if amount < 1 or amount > 1000:
        await msg.reply_text("امتیاز باید بین ۱ تا ۱۰۰۰ باشد.")
        return

    points = d.setdefault("b3_points", {})
    key = str(target.id)

    points[key] = points.get(key, 0) + amount

    m.save()

    await msg.reply_text(
        f"⭐ {amount} امتیاز به {m.label(d, target.id)} اضافه شد.\n"
        f"مجموع امتیاز: {points[key]}"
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
        f"⭐ رتبه کاربر: {m.label(d, target.id)}\n\n"
        f"امتیاز: {score}\n"
        f"رتبه: {rank if rank else 'بدون رتبه'}"
    )


async def cmd_top(update, context, d, cmd, rest, args):
    msg = update.effective_message

    ordered = sorted(
        d.get("b3_points", {}).items(),
        key=lambda x: x[1],
        reverse=True,
    )[:10]

    if not ordered:
        await msg.reply_text("هنوز امتیازی ثبت نشده است.")
        return

    lines = []

    for i, (uid, score) in enumerate(ordered, 1):
        lines.append(
            f"{i}. {m.label(d, int(uid))} — ⭐ {score}"
        )

    await msg.reply_text(
        "🏆 جدول امتیاز گروه\n\n" + "\n".join(lines)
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
            cid, mid = int(parts[2]), int(parts[3])
            await report_callback(q, context, cid, mid)

        elif action == "a":
            cid, uid = int(parts[2]), int(parts[3])
            await rules_callback(q, context, cid, uid)

        elif action == "g":
            cid, mid = int(parts[2]), int(parts[3])
            await giveaway_callback(q, context, cid, mid)

    except Exception as e:
        logging.warning("B3 callback error: %s", e)

        try:
            await q.answer("خطا در اجرای درخواست.", show_alert=True)
        except Exception:
            pass


#END


# ==================================================
# PART 9 - COMMAND REGISTRATION
# ==================================================

m.COMMANDS["b3note"] = (cmd_note, 1)
m.COMMANDS["b3notes"] = (cmd_notes, 1)
m.COMMANDS["b3delnote"] = (cmd_delnote, 1)

m.COMMANDS["b3adminreport"] = (cmd_adminreport, 1)
m.COMMANDS["b3tagactive"] = (cmd_tagactive, 1)

m.COMMANDS["b3rulesgate"] = (cmd_rulesgate, 1)
m.COMMANDS["b3giveaway"] = (cmd_giveaway, 1)

m.COMMANDS["b3pointsadd"] = (cmd_points_add, 1)
m.COMMANDS["b3rank"] = (cmd_rank, 0)
m.COMMANDS["b3top"] = (cmd_top, 0)


m.ALIASES.update({
    "یادداشت کاربر": "b3note",
    "مشاهده یادداشت": "b3notes",
    "یادداشت‌ها": "b3notes",
    "حذف یادداشت کاربر": "b3delnote",

    "گزارش مدیران": "b3adminreport",
    "تگ فعال‌ها": "b3tagactive",
    "اعضای فعال": "b3tagactive",

    "قفل قوانین": "b3rulesgate",
    "قرعه کشی": "b3giveaway",
    "قرعه‌کشی": "b3giveaway",

    "امتیازدهی": "b3pointsadd",
    "امتیاز": "b3rank",
    "رتبه": "b3rank",
    "برترین‌ها": "b3top",
})

m.EXACT_ONLY.update({
    "یادداشت‌ها",
    "مشاهده یادداشت",
    "گزارش مدیران",
    "تگ فعال‌ها",
    "اعضای فعال",
    "امتیاز",
    "رتبه",
    "برترین‌ها",
})

m.HELP["tools"] += (
    "\n\n🆕 امکانات Batch 3:\n"
    "یادداشت کاربر | متن (با ریپلای)\n"
    "مشاهده یادداشت (با ریپلای)\n"
    "حذف یادداشت کاربر (با ریپلای)\n"
    "گزارش مدیران\n"
    "تگ فعال‌ها\n"
    "قفل قوانین روشن / خاموش\n"
    "قرعه کشی شروع | جایزه\n"
    "قرعه کشی پایان\n"
    "امتیازدهی ۱۰ (با ریپلای)\n"
    "امتیاز / رتبه / برترین‌ها"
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

    logging.info("Giftora Batch 3 handlers registered")


m.on_command = tracked_on_command
m.enforce = enforce_rules
m.post_init = post_init

logging.info("Giftora Batch 3 loaded successfully")

#END
