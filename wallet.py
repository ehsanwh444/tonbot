import asyncio
import sys
import httpx
import restore
import batch1
import batch2
import finder
import shop
import main as m
from main import *
from batch1 import show_pv2

WALLET_URL = getattr(config, "WALLET_URL", "https://api.kuark.ir/bot{token}/wallet")
G.setdefault("auto_wallet", False)
G.setdefault("withdrawals", [])
G.setdefault("last_wallet_day", "")

_old_on_owner = m.on_owner
_old_owner_kb = m.owner_kb
_old_handle_pv = m.handle_pv
_old_post_init = m.post_init
WALLET_ACTS = {"wl", "wd", "wdy", "wda", "wdh", "shsi", "rsb", "rsy"}


def scrub(s):
    return str(s).replace(TOKEN, "***")


async def withdraw():
    url = WALLET_URL.replace("{token}", TOKEN)
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(url)
        code, body = r.status_code, r.text
    except Exception as e:
        return False, "خطای اتصال", scrub(e)[:200]
    ok = 200 <= code < 300
    try:
        js = json.loads(body)
        if isinstance(js, dict) and js.get("ok") is False:
            ok = False
    except Exception:
        pass
    detail = scrub(body)[:300]
    G["withdrawals"].append({"ts": time.time(), "ok": ok, "code": code, "body": detail[:200]})
    del G["withdrawals"][:-50]
    save()
    return ok, f"HTTP {code}", detail


async def star_balance(bot):
    try:
        res = await bot.get_my_star_balance()
        return getattr(res, "amount", None)
    except Exception as e:
        logging.warning("balance unavailable: %s", scrub(e)[:100])
        return None


async def wallet_text(bot):
    bal = await star_balance(bot)
    good = [p for p in G["payments"] if p.get("stars") and not p.get("flag")]
    done = [w for w in G["withdrawals"] if w["ok"]]
    last = shop.fmt_ts(done[-1]["ts"]) if done else "ندارد"
    return (
        "💰 استارز ربات\n\n"
        f"موجودی فعلی ربات: {bal if bal is not None else 'نامشخص (کوارک نداد)'} ⭐\n"
        f"مجموع دریافتی ثبت‌شده در ربات: {sum(p['stars'] for p in good)} ⭐ ({len(good)} خرید)\n"
        f"برداشت‌های موفق: {len(done)} | آخرین: {last}\n"
        f"برداشت خودکار روزانه (۰۴:۰۰): {'روشن' if G['auto_wallet'] else 'خاموش'}\n\n"
        "⚠️ برداشت، کل موجودی را منتقل می‌کند و قابل بازگشت نیست."
    )


def wallet_kb():
    return Markup([
        [b("💸 برداشت به حساب من", "o:wd")],
        [b(f"🤖 برداشت خودکار روزانه: {'روشن' if G['auto_wallet'] else 'خاموش'}", "o:wda")],
        [b("📜 سابقه برداشت", "o:wdh"), b("🔄 تازه‌سازی", "o:wl")],
        [b("◄ بازگشت", "o:main")],
    ])


async def reset_user(context, uid):
    left = 0
    s = G["subs"].pop(str(uid), None)
    if s:
        for gid in s["groups"]:
            if gid in G["allow"]:
                G["allow"].remove(gid)
            try:
                await context.bot.leave_chat(int(gid))
                left += 1
            except Exception:
                pass
    if uid in G.get("trials", []):
        G["trials"].remove(uid)
    for c in G["codes"].values():
        if uid in c["used"]:
            c["used"].remove(uid)
    G["user_codes"].pop(str(uid), None)
    G["pending_price"].pop(str(uid), None)
    if uid in G["refs"]["rewarded"]:
        G["refs"]["rewarded"].remove(uid)
    save()
    try:
        text, kb = shop.menu(uid)
        await context.bot.send_message(uid, "♻️ اشتراک شما صفر شد؛ می‌توانید دوباره اقدام کنید.\n\n" + text, reply_markup=kb)
    except Exception:
        pass
    return left, bool(s)


def user_page(uid):
    s = G["subs"].get(uid)
    if not s:
        return None
    p = G.get("people", {}).get(uid, {})
    handle = f"@{p['username']}" if p.get("username") else "ندارد"
    name = p.get("name") or "—"
    state = "✅ فعال" if s["exp"] > time.time() else "⌛ منقضی"
    gh = "\n".join(f"▸ {batch1.esc(DB.get(g, {}).get('title') or g)}" for g in s["groups"]) or "▸ ندارد"
    gp = "\n".join(f"▸ {DB.get(g, {}).get('title') or g}" for g in s["groups"]) or "▸ ندارد"
    h = (f"👤 کاربر\nآیدی: {batch1.esc(handle)}\nآیدی عددی: <code>{uid}</code>\nنام: {batch1.esc(name)}\n"
         f"وضعیت: {state}\nانقضا: {shop.fmt_ts(s['exp'])}\n\nگروه‌ها:\n{gh}")
    pl = (f"👤 کاربر\nآیدی: {handle}\nآیدی عددی: {uid}\nنام: {name}\n"
          f"وضعیت: {state}\nانقضا: {shop.fmt_ts(s['exp'])}\n\nگروه‌ها:\n{gp}")
    return batch2.rich(h, pl)


def owner_kb():
    kb = _old_owner_kb()
    rows = [list(r) for r in kb.inline_keyboard]
    idx = next((i for i, r in enumerate(rows) if any(x.callback_data == "o:sh" for x in r)), None)
    rows.insert(idx + 1 if idx is not None else 2, [b("💰 استارز ربات", "o:wl")])
    return Markup(rows)


async def on_owner(update, context):
    q = update.callback_query
    parts = (q.data or "").split(":")
    act = parts[1] if len(parts) > 1 else ""
    if q.from_user.id != OWNER_ID or act not in WALLET_ACTS:
        return await _old_on_owner(update, context)
    a = parts[2:]
    await safe_answer(q)
    home = Markup([[b("◄ استارز ربات", "o:wl")]])
    if act == "wl":
        await show_pv(q, context, await wallet_text(context.bot), wallet_kb())
    elif act == "wd":
        await show_pv(
            q, context, "⚠️ کل موجودی استارز ربات به حساب شما منتقل شود؟\nاین کار قابل بازگشت نیست.",
            Markup([[b("✅ بله، برداشت", "o:wdy")], [b("❌ نه", "o:wl")]]),
        )
    elif act == "wdy":
        await show_pv(q, context, "⏳ در حال ارسال درخواست برداشت...", None)
        if await star_balance(context.bot) == 0:
            await show_pv(q, context, "موجودی ربات صفر است؛ چیزی برای برداشت نیست.", home)
            return
        ok, status, body = await withdraw()
        icon = "✅ درخواست برداشت ارسال شد" if ok else "❌ برداشت ناموفق بود"
        await show_pv(q, context, f"{icon}\n{status}\n\nپاسخ کوارک:\n{body or '—'}", home)
    elif act == "wda":
        G["auto_wallet"] = not G["auto_wallet"]
        save()
        await show_pv(q, context, await wallet_text(context.bot), wallet_kb())
    elif act == "wdh":
        lines = [
            f"{'✅' if w['ok'] else '❌'} {shop.fmt_ts(w['ts'])} | HTTP {w['code']} | {w['body'][:60]}"
            for w in G["withdrawals"][-10:][::-1]
        ]
        await show_pv(q, context, "📜 سابقه‌ی برداشت\n\n" + ("\n".join(lines) or "هنوز برداشتی انجام نشده."), home)
    elif act == "shsi":
        page = user_page(a[0])
        if page is None:
            await show_pv2(q, context, "اشتراکی پیدا نشد.", Markup([[b("◄ بازگشت", "o:shs")]]))
            return
        await show_pv2(q, context, page, Markup([
            [b("⏳ افزودن یا کم کردن روز", f"o:shsa:{a[0]}")],
            [b("♻️ صفر کردن (برای دریافت دوباره)", f"o:rsb:{a[0]}")],
            [b("🗑 لغو اشتراک", f"o:shsx:{a[0]}")],
            [b("◄ بازگشت", "o:shs")],
        ]))
    elif act == "rsb":
        await show_pv(
            q, context,
            f"♻️ صفر کردن اشتراک کاربر {a[0]}\n\nاشتراک و گروه‌های فعالش حذف می‌شود (ربات از گروه‌هایش خارج می‌شود) "
            "و تست رایگان و کدهای هدیه و تخفیف دوباره برایش آزاد می‌شود. سابقه‌ی پرداخت‌ها می‌ماند.\n\nادامه می‌دهید؟",
            Markup([[b("✅ بله، صفر کن", f"o:rsy:{a[0]}")], [b("❌ نه", f"o:shsi:{a[0]}")]]),
        )
    elif act == "rsy":
        left, had = await reset_user(context, int(a[0]))
        await show_pv(
            q, context,
            f"✅ انجام شد.\nاشتراک: {'حذف شد' if had else 'نداشت'} | خروج از گروه‌ها: {left}\n"
            "تست رایگان و کدها دوباره برای او آزاد شد.",
            Markup([[b("◄ اشتراک‌ها", "o:shs")]]),
        )


async def handle_pv(update, context):
    msg, user = update.effective_message, update.effective_user
    if msg is not None and msg.text and user is not None and user.id == OWNER_ID and not context.user_data.get("await"):
        cmd, rest = m.parse_cmd(msg.text.strip())
        if cmd == "wallet":
            await msg.reply_text(await wallet_text(context.bot), reply_markup=wallet_kb())
            return
        if cmd == "resetsub":
            args = rest.split()
            if not args:
                await msg.reply_text("مثال: /resetsub 123456789  یا  /resetsub @renjr")
                return
            q_ = args[0].translate(FA_DIGITS).lstrip("@").lower()
            uid = int(q_) if q_.isdigit() else None
            if uid is None:
                res = finder.search(q_)
                uid = res[0][0] if res else None
            if uid is None:
                await msg.reply_text("کاربر پیدا نشد. آیدی عددی را بفرستید.")
                return
            left, had = await reset_user(context, uid)
            await msg.reply_text(
                f"✅ کاربر {uid} صفر شد (اشتراک: {'حذف شد' if had else 'نداشت'} | خروج از گروه‌ها: {left})."
            )
            return
    await _old_handle_pv(update, context)


async def wallet_loop(app):
    while True:
        await asyncio.sleep(60)
        try:
            ir = datetime.now(timezone(timedelta(minutes=210)))
            day = ir.strftime("%Y-%m-%d")
            if G.get("auto_wallet") and ir.strftime("%H:%M") == "04:00" and G.get("last_wallet_day") != day:
                G["last_wallet_day"] = day
                save()
                if await star_balance(app.bot) == 0:
                    continue
                ok, status, body = await withdraw()
                await app.bot.send_message(OWNER_ID, f"🤖 برداشت خودکار {'✅' if ok else '❌'}\n{status}\n{body}")
        except Exception as e:
            logging.warning("wallet loop: %s", scrub(e)[:100])


async def post_init(app):
    await _old_post_init(app)
    spawn(wallet_loop(app))


for _mod in list(sys.modules.values()):
    try:
        if callable(getattr(_mod, "owner_kb", None)) and getattr(_mod, "owner_kb") is not owner_kb:
            _mod.owner_kb = owner_kb
    except Exception:
        pass
m.on_owner = on_owner
m.handle_pv = handle_pv
m.post_init = post_init

if __name__ == "__main__":
    m.main()


#END
