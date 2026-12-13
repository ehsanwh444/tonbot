import btnfix
import main as m
from main import *

_old_gate = m.gate
_old_owner_cmd = m.owner_cmd


async def gate(update, context):
    user, chat, msg = update.effective_user, update.effective_chat, update.effective_message
    if G.get("restrict") and user is not None and chat is not None:
        in_group = chat.type in GROUP_TYPES
        if user.id == OWNER_ID:
            added = msg is not None and msg.new_chat_members and any(
                u.id == context.bot.id for u in msg.new_chat_members
            )
            if in_group and added and str(chat.id) not in G["allow"]:
                G["allow"].append(str(chat.id))
                save()
        elif in_group and str(chat.id) not in G["allow"]:
            try:
                await context.bot.leave_chat(chat.id)
            except Exception:
                pass
            raise ApplicationHandlerStop
        elif chat.type == ChatType.PRIVATE:
            if update.message is not None:
                try:
                    await update.message.reply_text("🔒 این ربات اختصاصی است.")
                except Exception:
                    pass
            raise ApplicationHandlerStop
    await _old_gate(update, context)


async def owner_cmd(update, context, cmd, args):
    msg = update.effective_message
    if cmd == "restrict":
        a = args[0].lower() if args else ""
        if a in ("on", "off"):
            G["restrict"] = a == "on"
            save()
            await msg.reply_text("✅ حالت اختصاصی " + ("روشن" if G["restrict"] else "خاموش") + " شد.")
        else:
            await msg.reply_text(
                f"حالت اختصاصی: {'روشن' if G.get('restrict') else 'خاموش'}\n"
                f"گروه‌های مجاز: {', '.join(G['allow']) or 'ندارد'}\n\n"
                "/restrict on | off\n/allow آیدی_گروه\n/disallow آیدی_گروه"
            )
        return
    if cmd in ("allow", "disallow"):
        if not args or not args[0].lstrip("-").isdigit():
            await msg.reply_text("مثال: /allow -1000000004626")
            return
        gid = str(int(args[0]))
        if cmd == "allow" and gid not in G["allow"]:
            G["allow"].append(gid)
        elif cmd == "disallow" and gid in G["allow"]:
            G["allow"].remove(gid)
        save()
        await msg.reply_text("✅ انجام شد.")
        return
    await _old_owner_cmd(update, context, cmd, args)


async def c_allow(update, context, d, cmd, rest, args):
    msg = update.effective_message
    if update.effective_user.id != OWNER_ID:
        return
    gid = str(msg.chat_id)
    if cmd == "allow":
        if gid not in G["allow"]:
            G["allow"].append(gid)
        text = "✅ این گروه مجاز شد."
    else:
        if gid in G["allow"]:
            G["allow"].remove(gid)
        text = "✅ این گروه از لیست مجاز حذف شد؛ ربات با اولین پیام اعضا از گروه خارج می‌شود."
    save()
    await msg.reply_text(text)


m.gate = gate
m.owner_cmd = owner_cmd
m.COMMANDS["allow"] = (c_allow, 1)
m.COMMANDS["disallow"] = (c_allow, 1)
m.OWNER_CMDS.update({"allow", "disallow", "restrict"})

if "allow" not in G:
    G["allow"] = groups()
    G["restrict"] = True
    save()

if __name__ == "__main__":
    m.main()


#END
