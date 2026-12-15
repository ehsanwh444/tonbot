import private
import main as m
from main import *

_old_gate = m.gate
_old_on_owner = m.on_owner
_old_pv_state = m.pv_state


async def gate(update, context):
    user, chat = update.effective_user, update.effective_chat
    if G.get("off") and user is not None and chat is not None:
        if not (user.id == OWNER_ID and chat.type == ChatType.PRIVATE):
            raise ApplicationHandlerStop
    await _old_gate(update, context)


def owner_kb():
    return Markup([
        [b("📊 آمار کلی", "o:stats"), b("👥 گروه‌ها", "o:groups")],
        [b("📢 پیام همگانی", "o:bc"), b("💬 صحبت در یک گروه", "o:talk")],
        [b("💾 بک‌آپ", "o:backup"), b("🚪 خروج از همه‌ی گروه‌ها", "o:lva")],
        [b("🧩 ویرایش همه‌ی دکمه‌ها", "o:all")],
        [b("🔘 دکمه‌های پیوی", "o:pvb"), b("🎛 دکمه‌های پنل گروه", "o:gb")],
        [b("✏️ متن استارت", "o:stext"), b("🚫 بن‌های سراسری", "o:bans")],
        [b(f"⏻ ربات: {'خاموش' if G['off'] else 'روشن'}", "o:power")],
    ])


async def on_owner(update, context):
    q = update.callback_query
    if q.from_user.id != OWNER_ID:
        return await _old_on_owner(update, context)
    parts = (q.data or "").split(":")
    act, a = parts[1], parts[2:]
    ud = context.user_data
    home = Markup([[b("◄ بازگشت", "o:main")]])
    if act == "power":
        await safe_answer(q)
        G["off"] = not G["off"]
        save()
        state = "⏸ خاموش (به هیچ گروهی جواب نمی‌دهد؛ فقط پنل مالک در پیوی کار می‌کند)" if G["off"] else "▶️ روشن"
        await show_pv(q, context, f"{OWNER_TEXT}\n\nوضعیت ربات: {state}", owner_kb())
    elif act == "lva":
        await safe_answer(q)
        n = len(groups())
        await show_pv(
            q, context,
            f"⚠️ ربات از همه‌ی {n} گروه خارج می‌شود. مطمئنی؟",
            Markup([[b("✅ بله، خارج شو", "o:lvay")], [b("❌ نه", "o:main")]]),
        )
    elif act == "lvay":
        await safe_answer(q)
        gs = groups()
        ok = 0
        for gid in gs:
            try:
                await context.bot.leave_chat(int(gid))
                ok += 1
            except Exception:
                pass
            await asyncio.sleep(0.2)
        if G.get("restrict"):
            G["allow"] = []
            save()
        await show_pv(q, context, f"🚪 از {ok} گروه از {len(gs)} گروه خارج شد.", home)
    elif act == "talk":
        await safe_answer(q)
        rows = [[b(f"{DB[k].get('title') or k}", f"o:tg:{k}")] for k in groups()[:40]]
        if ud.get("talk"):
            rows.append([b("⛔ پایان صحبت", "o:tstop")])
        rows.append([b("◄ بازگشت", "o:main")])
        now = f"\n\nگروه فعلی: {ud['talk']}" if ud.get("talk") else ""
        await show_pv(q, context, "💬 یک گروه را انتخاب کنید:" + now, Markup(rows))
    elif act == "tg":
        await safe_answer(q)
        ud["talk"] = int(a[0])
        title = DB.get(a[0], {}).get("title") or a[0]
        await show_pv(
            q, context,
            f"✅ حالا هر متنی که اینجا بفرستی، ربات توی «{title}» می‌فرستد.\nبرای تموم کردن بنویس: پایان",
            Markup([[b("⛔ پایان صحبت", "o:tstop")], [b("◄ بازگشت", "o:main")]]),
        )
    elif act == "tstop":
        await safe_answer(q)
        ud.pop("talk", None)
        await show_pv(q, context, OWNER_TEXT, owner_kb())
    else:
        await _old_on_owner(update, context)


async def pv_state(update, context):
    user, msg = update.effective_user, update.effective_message
    if user.id == OWNER_ID and msg is not None and msg.text:
        text = msg.text.strip()
        if text == "/version":
            await msg.reply_text(
                "✅ نسخه‌ی owner2 اجراست.\n"
                f"ربات: {'خاموش' if G['off'] else 'روشن'}\n"
                f"حالت اختصاصی: {'روشن' if G.get('restrict') else 'خاموش'}"
            )
            return True
        talk = context.user_data.get("talk")
        if talk and not context.user_data.get("await"):
            if text in ("پایان", "/endtalk"):
                context.user_data.pop("talk", None)
                await msg.reply_text("⛔ صحبت پایان یافت.")
                return True
            if not text.startswith("/") and text not in ("مالک", "پنل"):
                try:
                    await context.bot.send_message(talk, text)
                    await msg.reply_text("✅ ارسال شد.")
                except Exception as e:
                    await msg.reply_text(f"❌ ارسال نشد: {e}")
                return True
    return await _old_pv_state(update, context)


async def scheduler(app):
    while True:
        await asyncio.sleep(20)
        if G.get("off"):
            continue
        try:
            now = time.time()
            ir = datetime.now(timezone(timedelta(minutes=210)))
            hm, day = ir.strftime("%H:%M"), ir.strftime("%Y-%m-%d")
            for cid, until in list(CALM.items()):
                if until < now and CALM_ANN.get(cid):
                    CALM_ANN[cid] = False
                    await app.bot.send_message(cid, "✅ حالت آرام خاموش شد.")
            for key in groups():
                for item in DB[key].get("sched", []):
                    if item["time"] == hm and item.get("last") != day:
                        item["last"] = day
                        save()
                        await app.bot.send_message(int(key), item["text"])
        except Exception as e:
            logging.warning("scheduler: %s", e)


m.gate = gate
m.owner_kb = owner_kb
m.on_owner = on_owner
m.pv_state = pv_state
m.scheduler = scheduler

if __name__ == "__main__":
    m.main()


#END
