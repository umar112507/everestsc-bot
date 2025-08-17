import asyncio
from collections import defaultdict
from aiogram import Bot, types
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, CallbackQuery
from aiogram.filters import Command
from aiogram import Router
from aiogram import F
from aiogram import Dispatcher
from aiogram import html
from aiogram.client.session.aiohttp import AiohttpSession
from config import BOT_TOKEN, CHANNEL_ID, ADMINS, BONUS_TRIGGER, TOP_LIMIT, CHECK_BUTTON_TEXT, JOIN_TEXT, RULES_TEXT

### ADMIN FOYDALANUVCHILAR RO'YXATI
# O'Z TELEGRAM ID'ingizni quyida qo'shing:
MY_TELEGRAM_ID = 8120152003  # <-- O'zingizning ID ni yozing
if MY_TELEGRAM_ID not in ADMINS:
    ADMINS.append(MY_TELEGRAM_ID)


from database import db_connect, safe_decrement

from aiogram.client.bot import DefaultBotProperties
bot = Bot(token=BOT_TOKEN, session=AiohttpSession(), default=DefaultBotProperties(parse_mode="HTML"))
router = Router()

conn, cur = db_connect()

# --- Helperlar ---
async def is_subscribed(user_id: int) -> bool:
    # Try both username and numeric ID for channel
    try:
        channel = CHANNEL_ID
        if isinstance(channel, str) and not channel.startswith("@"):
            channel = f"@{channel}"
        member = await bot.get_chat_member(channel, user_id)
        status = member.status
        if isinstance(status, str) and status in ("member", "administrator", "creator"):
            return True
        return False
    except Exception:
        return False

def main_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🔗 Referal link", callback_data="mylink"),
                InlineKeyboardButton(text="🎯 Statistika", callback_data="stats"),
            ],
            [
                InlineKeyboardButton(text="🏆 Top", callback_data="top"),
                InlineKeyboardButton(text=CHECK_BUTTON_TEXT, callback_data="check_sub"),
            ],
            [
                InlineKeyboardButton(text="ℹ️ Qoidalar", callback_data="rules"),
            ],
        ]
    )
    return kb

def admin_menu_kb() -> InlineKeyboardMarkup:
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="📊 Umumiy statistika", callback_data="admin_overview"),
                InlineKeyboardButton(text="👥 Oxirgi 20 foydalanuvchi", callback_data="admin_last20"),
            ],
            [
                InlineKeyboardButton(text="🛡 Anti-cheat tekshirish", callback_data="admin_anticheat"),
                InlineKeyboardButton(text="⬇️ CSV eksport", callback_data="admin_export"),
            ],
        ]
    )
    return kb

async def ensure_user_row(user_id: int, invited_by: int = None):
    cur.execute("SELECT user_id FROM users WHERE user_id=?", (user_id,))
    if cur.fetchone() is None:
        cur.execute("INSERT INTO users(user_id, invited_by) VALUES(?, ?)", (user_id, invited_by))
        conn.commit()

async def try_credit_inviter(invited_id: int):
    # Faqat bir marta kreditlanadi va faqat obuna bo'lgan bo'lsa
    cur.execute("SELECT invited_by, credited FROM users WHERE user_id=?", (invited_id,))
    row = cur.fetchone()
    if not row:
        return False

    inviter_id = row["invited_by"]
    credited = row["credited"]
    if not inviter_id or credited == 1:
        return False

    # Obunani tekshirish
    if await is_subscribed(invited_id):
        cur.execute("UPDATE users SET points = points + 1 WHERE user_id=?", (inviter_id,))
        cur.execute("UPDATE users SET credited = 1 WHERE user_id=?", (invited_id,))
        conn.commit()

        # Bonus tekshirish
        cur.execute("SELECT points, bonus FROM users WHERE user_id=?", (inviter_id,))
        p_row = cur.fetchone()
        if p_row:
            points = p_row["points"] or 0
            bonus = p_row["bonus"] or 0
            if points >= BONUS_TRIGGER * (bonus + 1):
                cur.execute("UPDATE users SET bonus = bonus + 1 WHERE user_id=?", (inviter_id,))
                conn.commit()
                try:
                    await bot.send_message(inviter_id, f"🎉 Tabriklaymiz! {BONUS_TRIGGER} ta obunachi chaqirdingiz va 1 bonus oldingiz!")
                except Exception:
                    pass
        return True
    return False


# Per-user last message tracking
user_last_message = defaultdict(lambda: None)

# --- /start ---
@router.message(Command(commands=['start']))
async def cmd_start(message: types.Message):
    print(f"/start handler: user_id={message.from_user.id}, username={message.from_user.username}")
    try:
        user_id = message.from_user.id
        # Delete previous bot message if exists
        last_msg_id = user_last_message[user_id]
        if last_msg_id:
            try:
                await bot.delete_message(chat_id=user_id, message_id=last_msg_id)
            except Exception:
                pass

        # aiogram 3.x: get_args() yo'q, message.text dan foydalanamiz
        args = None
        if message.text:
            parts = message.text.split()
            if len(parts) > 1:
                args = parts[1]
        invited_by = int(args) if args and args.isdigit() and int(args) != user_id else None
        await ensure_user_row(user_id, invited_by)

        if message.from_user.username and message.from_user.username.lower() == 'abdumom1novvv':
            if user_id not in ADMINS:
                ADMINS.append(user_id)

        link = f"https://t.me/{(await bot.me()).username}?start={user_id}"

        commands_list = (
            "\n<b>Bot buyruqlari:</b>\n"
            "/start - Botni ishga tushirish\n"
            "/mylink - Referal linkingiz\n"
            "/stats - Statistika\n"
            "/top - Top chaqiruvchilar\n"
            "/rules - Qoidalar\n"
        )
        if user_id in ADMINS:
            commands_list += (
                "/admin - Admin panel (faqat adminlar uchun)\n"
                "/check - Anti-cheat (faqat adminlar uchun)\n"
            )

        if not await is_subscribed(user_id):
            join_kb = InlineKeyboardMarkup(
                inline_keyboard=[
                    [InlineKeyboardButton(text="Kanalga qo'shiling", url="https://t.me/Everest_SC")],
                    [InlineKeyboardButton(text=CHECK_BUTTON_TEXT, callback_data="check_sub")],
                ]
            )
            text = (
                "👋 Salom! Bu referal tizimli bot\n"
                f"{JOIN_TEXT}\n"
                "Kanalga obuna bo'ling va '✅ Tekshirish' tugmasini bosing."
                f"{commands_list}"
            )
            sent = await message.answer(text, reply_markup=join_kb)
        else:
            text = (
                "👋 Salom! Bu referal tizimli bot\n"
                f"{JOIN_TEXT}\n"
                "Quyidagi menyudan foydalaning:" 
                f"{commands_list}"
            )
            sent = await message.answer(text, reply_markup=main_menu_kb())
        # Track last sent message id
        user_last_message[user_id] = sent.message_id
    except Exception as e:
        print(f"/start handler error: {e}")

# --- /mylink ---
@router.message(Command(commands=['mylink']))
async def cmd_mylink(message: types.Message):
    await send_mylink(message.chat.id)

async def send_mylink(chat_id: int):
    # Referal link bot uchun
    bot_username = (await bot.me()).username
    link = f"https://t.me/{bot_username}?start={chat_id}"
    await bot.send_message(chat_id, f"🔗 Sizning referal linkingiz:\n{link}")

# --- /stats ---
@router.message(Command(commands=['stats']))
async def cmd_stats(message: types.Message):
    await send_stats(message.chat.id)

async def send_stats(chat_id: int):
    cur.execute("SELECT points, bonus FROM users WHERE user_id=?", (chat_id,))
    row = cur.fetchone()
    points, bonus = (row['points'] if row else 0, row['bonus'] if row else 0)
    await bot.send_message(chat_id, f"📊 Statistika:\n— Referal(lar): <b>{points}</b>\n— Bonus: <b>{bonus}</b>")

# --- /top ---
@router.message(Command(commands=['top']))
async def cmd_top(message: types.Message):
    await send_top(message.chat.id)

async def send_top(chat_id: int):
    cur.execute("SELECT user_id, points FROM users ORDER BY points DESC, user_id ASC LIMIT ?", (TOP_LIMIT,))
    rows = cur.fetchall()
    text = "🏆 TOP chaqiruvchilar:\n\n"
    if not rows:
        text += "Hozircha ma'lumot yo'q."
    else:
        for i, row in enumerate(rows, 1):
            uid, pts = row["user_id"], row["points"]
            text += f"{i}. <a href='tg://user?id={uid}'>Foydalanuvchi</a> — {pts} ta\n"
    await bot.send_message(chat_id, text, disable_web_page_preview=True)

# --- /admin ---
@router.message(Command(commands=['admin']))
async def cmd_admin(message: types.Message):
    if message.from_user.id not in ADMINS:
        return
    await message.answer("👨‍💻 Admin panel:", reply_markup=admin_menu_kb())

# --- Callbacklar (user) ---
@router.callback_query(F.data.in_(["mylink", "stats", "top", "check_sub", "rules"]))
async def user_callbacks(call: CallbackQuery):
    try:
        await call.answer()
    except Exception as e:
        print(f"call.answer() error: {e}")
    if call.data == "mylink":
        await send_mylink(call.from_user.id)
    elif call.data == "stats":
        await send_stats(call.from_user.id)
    elif call.data == "top":
        await send_top(call.from_user.id)
    elif call.data == "rules":
        txt = RULES_TEXT.replace("{BONUS_TRIGGER}", str(BONUS_TRIGGER))
        await call.message.answer(txt)
    elif call.data == "check_sub":
        credited = await try_credit_inviter(call.from_user.id)
        if await is_subscribed(call.from_user.id):
            # Eski xabarlarni o'chiramiz
            try:
                await call.message.delete()
            except Exception:
                pass
            # Asosiy menyuni chiqaramiz
            await bot.send_message(call.from_user.id,
                "👋 Salom! Bu referal tizimli bot\n"
                f"{JOIN_TEXT}\n"
                "Quyidagi menyudan foydalaning:",
                reply_markup=main_menu_kb()
            )
            # Kreditlash natijasini ko'rsatish
            if credited:
                await bot.send_message(call.from_user.id, "✅ Obuna tasdiqlandi. Referalingiz bo'yicha hisoblandi!")
                await send_stats(call.from_user.id)
            else:
                await bot.send_message(call.from_user.id, "ℹ️ Siz allaqachon obunachisiz yoki referal orqali kelmagansiz.")
        else:
            await call.message.answer("❌ Hali obuna bo'lmadingiz. Kanalga obuna bo'ling va yana '✅ Tekshirish'ni bosing.")

# --- Callbacklar (admin) ---
@router.callback_query(F.data.startswith("admin_"))
async def admin_callbacks(call: CallbackQuery):
    if call.from_user.id not in ADMINS:
        await call.answer("Adminlar uchun!", show_alert=True)
        return
    await call.answer()

    if call.data == "admin_overview":
        cur.execute("SELECT COUNT(*) AS cnt FROM users")
        total = cur.fetchone()["cnt"]
        cur.execute("SELECT SUM(points) AS sp FROM users")
        total_points = cur.fetchone()["sp"] or 0
        cur.execute("SELECT SUM(bonus) AS sb FROM users")
        total_bonus = cur.fetchone()["sb"] or 0
        await call.message.answer(
            f"📊 Umumiy statistika:\n"
            f"— Foydalanuvchilar: <b>{total}</b>\n"
            f"— Jami referallar: <b>{total_points}</b>\n"
            f"— Jami bonuslar: <b>{total_bonus}</b>"
        )

    elif call.data == "admin_last20":
        cur.execute("SELECT user_id, invited_by, credited, created_at FROM users ORDER BY created_at DESC LIMIT 20")
        rows = cur.fetchall()
        if not rows:
            await call.message.answer("Ma'lumot yo'q.")
        else:
            lines = ["🧾 Oxirgi 20 foydalanuvchi:\n"]
            for r in rows:
                lines.append(f"• {r['user_id']} | invited_by={r['invited_by']} | credited={r['credited']} | {r['created_at']}")
            await call.message.answer("\n".join(lines))

    elif call.data == "admin_anticheat":
        # credited=1 bo'lgan referallar uchun: kanaldan chiqqanmi?
        cur.execute("SELECT user_id, invited_by FROM users WHERE invited_by IS NOT NULL AND credited=1")
        rows = cur.fetchall()
        removed = 0
        for r in rows:
            uid = r["user_id"]
            inviter = r["invited_by"]
            try:
                channel = CHANNEL_ID
                if isinstance(channel, str) and not channel.startswith("@"):
                    channel = f"@{channel}"
                member = await bot.get_chat_member(channel, uid)
                status = member.status
                if isinstance(status, str) and status == "left":
                    # kreditni bekor qilish
                    safe_decrement(cur, inviter, amount=1)
                    cur.execute("UPDATE users SET credited=0 WHERE user_id=?", (uid,))
                    conn.commit()
                    removed += 1
            except Exception:
                # foydalanuvchi topilmasa ham kreditni bekor qilamiz
                safe_decrement(cur, inviter, amount=1)
                cur.execute("UPDATE users SET credited=0 WHERE user_id=?", (uid,))
                conn.commit()
                removed += 1
        await call.message.answer(f"🛡 Anti-cheat tugadi. Bekor qilinganlar: <b>{removed}</b>")

    elif call.data == "admin_export":
        # CSV eksport
        import csv, io
        cur.execute("SELECT user_id, invited_by, points, bonus, credited, created_at FROM users ORDER BY user_id ASC")
        rows = cur.fetchall()
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["user_id","invited_by","points","bonus","credited","created_at"])
        for r in rows:
            writer.writerow([r["user_id"], r["invited_by"], r["points"], r["bonus"], r["credited"], r["created_at"]])
        csv_data = output.getvalue()
        await bot.send_document(call.from_user.id, types.InputFile.from_buffer(
            buffer=io.BytesIO(csv_data.encode("utf-8")),
            filename="users_export.csv"
        ))
        await call.message.answer("✅ CSV eksport yuborildi (shaxsiy xabarda).")

# --- Qo'shimcha commandlar (ixtiyoriy qulayliklar) ---
@router.message(Command(commands=['rules']))
async def cmd_rules(message: types.Message):
    txt = RULES_TEXT.replace("{BONUS_TRIGGER}", str(BONUS_TRIGGER))
    await message.answer(txt)

@router.message(Command(commands=['check']))
async def cmd_check(message: types.Message):
    # Admin uchun tezkor anti-cheat
    if message.from_user.id not in ADMINS:
        return
    await admin_callbacks(types.CallbackQuery(id="0", from_user=message.from_user, chat_instance="", data="admin_anticheat", message=message))


# --- Anticheat background task ---
import time
async def anticheat_background():
    while True:
        try:
            cur.execute("SELECT user_id, invited_by FROM users WHERE invited_by IS NOT NULL AND credited=1")
            rows = cur.fetchall()
            for r in rows:
                uid = r["user_id"]
                inviter = r["invited_by"]
                try:
                    channel = CHANNEL_ID
                    if isinstance(channel, str) and not channel.startswith("@"):
                        channel = f"@{channel}"
                    member = await bot.get_chat_member(channel, uid)
                    status = member.status
                    if isinstance(status, str) and status == "left":
                        safe_decrement(cur, inviter, amount=1)
                        cur.execute("UPDATE users SET credited=0 WHERE user_id=?", (uid,))
                        conn.commit()
                except Exception:
                    safe_decrement(cur, inviter, amount=1)
                    cur.execute("UPDATE users SET credited=0 WHERE user_id=?", (uid,))
                    conn.commit()
        except Exception:
            pass
        await asyncio.sleep(5)

# --- Botni ishga tushirish ---
async def main():
    dp = Dispatcher()
    dp.include_router(router)
    print("Bot ishga tushmoqda...")
    # Anticheat background task
    asyncio.create_task(anticheat_background())
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
