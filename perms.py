import fixes
import main as m
from main import *

PERM_FIELDS = [
    ("can_delete_messages", "حذف پیام‌ها", "قفل‌ها، فیلتر و ضد اسپم"),
    ("can_restrict_members", "محدود و بن کردن اعضا", "بن، سکوت، اخراج"),
    ("can_pin_messages", "سنجاق پیام", ""),
    ("can_invite_users", "دعوت کاربران", ""),
    ("can_change_info", "تغییر اطلاعات گروه", ""),
    ("can_promote_members", "افزودن مدیر", ""),
    ("can_manage_chat", "مدیریت چت", ""),
    ("can_manage_topics", "مدیریت تاپیک‌ها", ""),
    ("can_post_messages", "ارسال پیام (کانال)", ""),
    ("can_edit_messages", "ویرایش پیام (کانال)", ""),
    ("is_anonymous", "ادمین ناشناس", ""),
]
STATUS_NAMES = {
    "administrator": "ادمین", "creator": "مالک", "owner": "مالک", "member": "عضو عادی",
    "restricted": "عضو محدودشده", "left": "خارج شده", "kicked": "بن شده",
}

_old_on_owner = m.on_owner
_old_gm_page = fixes.gm_page
_old_gm_list_kb = fixes.gm_list_kb


def mark(v):
    return "✅" if v is True else "❌" if v is False else "❔"


async def bot_perms(bot, cid):
    try:
        mem = await bot.get_chat_member(cid, bot.id)
        return mem, None
    except Exception as e:
        return None, str(e)


def status_of(mem):
    return str(getattr(mem.status, "value", mem.status)).lower()


def perms_text(title, gid, mem, err):
    head = f"🔐 دسترسی‌های ربات\n{title}\nآیدی: {gid}\n\n"
    if mem is None:
        return (
            head + "⚠️ کوارک اطلاعات عضویت ربات را نداد.\n"
            f"({(err or '')[:120]})\n\nاگر ربات در گروه نیست آن را اضافه کنید. "
            "اگر هست و باز هم همین پیام آمد، کوارک این اطلاعات را در اختیار ربات نمی‌گذارد."
        )
    st = status_of(mem)
    lines = [f"وضعیت: {STATUS_NAMES.get(st, st)}"]
    warn = []
    if st in ("creator", "owner"):
        lines.append("✅ همه‌ی دسترسی‌ها")
    elif st == "administrator":
        shown = 0
        for field, fa_name, use in PERM_FIELDS:
            val = getattr(mem, field, None)
            if val is None:
                continue
            shown += 1
            lines.append(f"{mark(val)} {fa_name}" + (f"  ({use})" if use else ""))
        if not shown:
            lines.append("❔ کوارک جزئیات دسترسی را نداد (فقط می‌دانیم ادمین است).")
        if getattr(mem, "can_delete_messages", None) is False:
            warn.append("⚠️ بدون دسترسی «حذف پیام‌ها»، قفل‌ها و فیلتر کار نمی‌کنند.")
        if getattr(mem, "can_restrict_members", None) is False:
            warn.append("⚠️ بدون دسترسی «محدود کردن اعضا»، بن و اخراج واقعی کار نمی‌کنند.")
    else:
        lines.append("❌ ربات ادمین نیست؛ حذف پیام و بن کار نمی‌کند. ربات را ادمین کنید.")
    text = head + "\n".join(lines)
    if warn:
        text += "\n\n" + "\n".join(warn)
    return text + "\n\n(❔ یعنی کوارک آن مورد را نداده است)"


async def overview(bot):
    lines = []
    for gid in list(G.get("allow", []))[:15]:
        title = DB.get(gid, {}).get("title") or gid
        mem, err = await bot_perms(bot, int(gid))
        if mem is None:
            lines.append(f"⚠️ {title}: اطلاعات نداد")
        else:
            st = status_of(mem)
            if st in ("creator", "owner"):
                lines.append(f"✅ {title}: مالک")
            elif st == "administrator":
                lines.append(
                    f"{title}: ادمین | حذف {mark(getattr(mem, 'can_delete_messages', None))}"
                    f" | بن {mark(getattr(mem, 'can_restrict_members', None))}"
                )
            else:
                lines.append(f"❌ {title}: {STATUS_NAMES.get(st, st)}")
        await asyncio.sleep(0.3)
    return "🔐 دسترسی ربات در گروه‌های مجاز\n\n" + ("\n".join(lines) or "گروه مجازی وجود ندارد.")


def gm_page(gid):
    text, kb = _old_gm_page(gid)
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(2, [b("🔐 دسترسی‌های ربات", f"o:gmp:{gid}")])
    return text, Markup(rows)


def gm_list_kb():
    kb = _old_gm_list_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    rows.insert(len(rows) - 1, [b("🔐 دسترسی ربات در همه‌ی گروه‌ها", "o:gmpa")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID or not (q.data or "").startswith("o:gmp"):
        return await _old_on_owner(update, context)
    parts = q.data.split(":")
    act, a = parts[1], parts[2:]
    await safe_answer(q)
    if act == "gmp":
        gid = a[0]
        mem, err = await bot_perms(context.bot, int(gid))
        title = DB.get(gid, {}).get("title") or gid
        await show_pv(
            q, context, perms_text(title, gid, mem, err),
            Markup([[b("🔄 بررسی دوباره", f"o:gmp:{gid}")], [b("◄ بازگشت", f"o:gmi:{gid}")]]),
        )
    elif act == "gmpa":
        text = await overview(context.bot)
        await show_pv(q, context, text, Markup([[b("🔄 بررسی دوباره", "o:gmpa")], [b("◄ بازگشت", "o:gm")]]))


async def c_perms(update, context, d, cmd, rest, args):
    msg = update.effective_message
    mem, err = await bot_perms(context.bot, msg.chat_id)
    await msg.reply_text(perms_text(d["title"] or str(msg.chat_id), msg.chat_id, mem, err))


fixes.gm_page = gm_page
fixes.gm_list_kb = gm_list_kb
m.on_owner = on_owner
m.COMMANDS["perms"] = (c_perms, 1)
m.ALIASES["دسترسی ربات"] = "perms"

if __name__ == "__main__":
    m.main()


#END
