import logging
import os
import random
import string
import requests
import yt_dlp
from datetime import datetime, timedelta
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CommandHandler,
    CallbackQueryHandler,
    MessageHandler,
    filters,
    ContextTypes,
    ConversationHandler,
)

# ====== تنظیمات اولیه ======
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

TOKEN = "8750316810:AAEkE33d5cg2sZ2OmW_Y_GmWbfQ-pnqsu7g"  # جایگزین کن
AUDD_TOKEN = "a0ecf33258cb050c84174298eba3b191"  # جایگزین کن
ADMIN_ID = 123456789  # جایگزین کن

# ====== وضعیت‌های ConversationHandler ======
(
    TRANSLATE_TEXT,
    TRANSLATE_SOURCE,
    TRANSLATE_TARGET,
    ANONYMOUS_MSG_SEND,
    ANONYMOUS_MSG_LOGIN,
    ANONYMOUS_MSG_VIEW,
    CHAT_PROFILE_NAME,
    CHAT_PROFILE_GENDER,
    CHAT_PROFILE_CITY,
    CHAT_PROFILE_AGE,
    CHAT_ADVANCED_CITY,
    CHAT_ADVANCED_GENDER,
    CHAT_ADVANCED_AGE,
) = range(13)

# ====== دیتابیس موقت در حافظه (برای نسخه نهایی از Redis یا SQLite استفاده کن) ======
user_data = {}  # اطلاعات کاربران
anonymous_rooms = {}  # اتاق‌های پیام ناشناس
chat_queue = []  # صف انتظار چت ناشناس
active_chats = {}  # چت‌های فعال ناشناس

# ====== لیست شهرهای ایران ======
IRAN_CITIES = [
    "تهران", "مشهد", "اصفهان", "کرج", "شیراز", "تبریز", "قم", "اهواز", "کرمانشاه",
    "ارومیه", "رشت", "زاهدان", "همدان", "کرمان", "یزد", "اردبیل", "بندرعباس", "اراک",
    "اسلامشهر", "زنجان", "سنندج", "قزوین", "خرم‌آباد", "گرگان", "ساری", "شهریار",
    "قدس", "کاشان", "ملارد", "دزفول", "نیشابور", "ورامین", "نجف‌آباد", "سبزوار",
    "آمل", "بابل", "قائم‌شهر", "بجنورد", "بیرجند", "ایلام", "شهرکرد", "یاسوج",
    "سمنان", "بوشهر", "بندر انزلی", "مراغه", "میاندوآب", "خوی", "سقز", "مریوان",
    "مهاباد", "بوکان", "پیرانشهر", "چابهار", "ایرانشهر", "زابل", "جهرم", "مرودشت",
    "فسا", "کازرون", "لار", "سیرجان", "رفسنجان", "جیرفت", "بم", "شاهرود", "دامغان",
    "گنبد کاووس", "علی‌آباد کتول", "بهبهان", "آبادان", "خرمشهر", "ماهشهر", "شوشتر",
    "اندیمشک", "ایذه", "بروجرد", "دورود", "کوهدشت", "الیگودرز", "ملایر", "نهاوند",
    "تویسرکان", "کبودرآهنگ", "اسدآباد", "ساوه", "خمین", "محلات", "تفرش", "لاهیجان",
    "لنگرود", "تالش", "آستارا", "فومن", "رودسر", "چالوس", "تنکابن", "نور", "بهشهر",
    "نکا", "بابلسر", "محمودآباد", "فریدونکنار", "میانه", "اهر", "بناب", "شبستر",
    "سراب", "هریس", "بستان‌آباد", "هشترود", "خلخال", "مشگین‌شهر", "پارس‌آباد",
    "گرمی", "بیله‌سوار", "نمین", "نیر", "سرعین", "اردکان", "میبد", "مهریز",
    "تفت", "بافق", "ابرکوه", "خاتم", "طبس", "فردوس", "قائن", "نهبندان", "سرایان",
    "بشرویه", "خواف", "تربت جام", "تربت حیدریه", "کاشمر", "چناران", "قوچان",
    "درگز", "فریمان", "تایباد", "سرخس", "بردسکن", "کلات", "گناباد", "خلیل‌آباد",
    "شیروان", "اسفراین", "فاروج", "گرمه", "جاجرم", "مانه و سملقان", "راز و جرگلان",
]

# ====== زبان‌های مترجم ======
LANGUAGES = {
    "fa": "🇮🇷 فارسی",
    "en": "🇬🇧 انگلیسی",
    "ar": "🇸🇦 عربی",
    "tr": "🇹🇷 ترکی استانبولی",
    "fr": "🇫🇷 فرانسوی",
    "de": "🇩🇪 آلمانی",
    "it": "🇮🇹 ایتالیایی",
    "es": "🇪🇸 اسپانیایی",
    "ru": "🇷🇺 روسی",
    "ja": "🇯🇵 ژاپنی",
    "ko": "🇰🇷 کره‌ای",
    "zh-cn": "🇨🇳 چینی ساده",
    "hi": "🇮🇳 هندی",
    "pt": "🇵🇹 پرتغالی",
    "nl": "🇳🇱 هلندی",
}


# ====== توابع کمکی ======
def get_user(user_id):
    """دریافت اطلاعات کاربر یا ایجاد کاربر جدید"""
    if user_id not in user_data:
        user_data[user_id] = {
            "balance": 100,
            "username": None,
            "profile_name": None,
            "profile_gender": None,
            "profile_city": None,
            "profile_age": None,
            "last_daily": None,
            "expenses": [],
        }
    return user_data[user_id]


def generate_code(length, chars):
    """تولید کد تصادفی"""
    return "".join(random.choices(chars, k=length))


def create_city_keyboard(columns=2):
    """ساخت کیبورد شهرها"""
    buttons = []
    row = []
    for city in IRAN_CITIES:
        row.append(InlineKeyboardButton(city, callback_data=f"city_{city}"))
        if len(row) == columns:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("⏪ برگشت", callback_data="back_to_chat_menu")])
    return InlineKeyboardMarkup(buttons)


# ====== کیبوردهای اصلی ======
MAIN_MENU_KEYBOARD = InlineKeyboardMarkup(
    [
        [InlineKeyboardButton("🎧 موسیقی‌یاب", callback_data="music")],
        [InlineKeyboardButton("💬 چت ناشناس", callback_data="anonymous_chat")],
        [InlineKeyboardButton("👤 پروفایل", callback_data="profile")],
        [InlineKeyboardButton("🌐 مترجم", callback_data="translate")],
        [InlineKeyboardButton("✉️ پیام ناشناس", callback_data="anonymous_msg")],
        [InlineKeyboardButton("💱 هزینه‌های کم شدن پول", callback_data="expenses_list")],
        [InlineKeyboardButton("💵 پول روزانه", callback_data="daily_money")],
    ]
)

BACK_TO_MAIN = InlineKeyboardMarkup(
    [[InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")]]
)

# ====== منوی اصلی ======
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """استارت ربات"""
    user = get_user(update.effective_user.id)
    await update.message.reply_text(
        "👾 سلام! خیلی خوش اومدی لطفا انتخاب کن:", reply_markup=MAIN_MENU_KEYBOARD
    )


async def main_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت کلیک روی منوی اصلی"""
    query = update.callback_query
    await query.answer()
    choice = query.data

    if choice == "main_menu":
        await query.edit_message_text(
            "👾 سلام! خیلی خوش اومدی لطفا انتخاب کن:", reply_markup=MAIN_MENU_KEYBOARD
        )

    elif choice == "music":
        context.user_data["mode"] = "music"
        await query.edit_message_text(
            "👾 خب، لینک یا ویدیویی بفرست تا من برات پیدا کنم!",
            reply_markup=BACK_TO_MAIN,
        )

    elif choice == "anonymous_chat":
        await show_anonymous_chat_menu(query)

    elif choice == "profile":
        await show_profile(query)

    elif choice == "translate":
        context.user_data["mode"] = "translate_waiting"
        await query.edit_message_text(
            "👾 میتونی برای ترجمه متنت رو بفرستی", reply_markup=BACK_TO_MAIN
        )
        return TRANSLATE_TEXT

    elif choice == "anonymous_msg":
        await show_anonymous_msg_menu(query)

    elif choice == "expenses_list":
        await show_expenses(query)

    elif choice == "daily_money":
        await claim_daily_money(query)


# ====== پروفایل ======
async def show_profile(query):
    """نمایش پروفایل کاربر"""
    user = get_user(query.from_user.id)
    username = user.get("username", "تنظیم نشده")
    balance = user.get("balance", 0)

    text = f"""👤 **پروفایل شما**

🆔 نام کاربری: {username}
💵 پول: {balance}$"""

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("✏️ تنظیم نام کاربری", callback_data="set_username")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")],
        ]
    )

    await query.edit_message_text(text, reply_markup=keyboard, parse_mode="Markdown")


async def set_username_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """تنظیم نام کاربری"""
    query = update.callback_query
    await query.answer()

    await query.edit_message_text(
        "👾 نام کاربری خود را فقط ۱۰ حرف و به انگلیسی بگذارید و بدون فاصله",
        reply_markup=BACK_TO_MAIN,
    )
    context.user_data["mode"] = "setting_username"


async def handle_username(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره نام کاربری"""
    username = update.message.text.strip()
    user_id = update.effective_user.id

    # اعتبارسنجی
    if len(username) > 10 or not username.isascii() or " " in username:
        await update.message.reply_text(
            "❌ نام کاربری باید حداکثر ۱۰ حرف انگلیسی و بدون فاصله باشد. دوباره تلاش کن:",
            reply_markup=BACK_TO_MAIN,
        )
        return

    user_data[user_id]["username"] = username
    context.user_data["mode"] = None
    await update.message.reply_text(
        f"✅ نام کاربری شما با موفقیت تنظیم شد: {username}",
        reply_markup=MAIN_MENU_KEYBOARD,
    )


# ====== پول روزانه ======
async def claim_daily_money(query):
    """دریافت پول روزانه"""
    user = get_user(query.from_user.id)
    now = datetime.now()

    if user.get("last_daily"):
        last = datetime.fromisoformat(user["last_daily"])
        if now - last < timedelta(hours=24):
            remaining = timedelta(hours=24) - (now - last)
            hours = remaining.seconds // 3600
            minutes = (remaining.seconds % 3600) // 60
            await query.edit_message_text(
                f"👾 شما برای گرفتن هدیه روزانه باید ۲۴ ساعت بعد گرفتن جایزه خود صبر کنید 🚫\n"
                f"⏳ زمان باقی‌مانده: {hours} ساعت و {minutes} دقیقه",
                reply_markup=BACK_TO_MAIN,
            )
            return

    user["balance"] += 100
    user["last_daily"] = now.isoformat()
    await query.edit_message_text(
        f"👾 ۱۰۰ دلار گرفتی 😁\n💰 موجودی فعلی: {user['balance']}$",
        reply_markup=BACK_TO_MAIN,
    )


# ====== هزینه‌ها ======
async def show_expenses(query):
    """نمایش لیست هزینه‌ها"""
    text = """👾 **قیمت های ما :**

🎧 یافتن هر یک موسیقی (اگر پیدا نشود، پول برمی‌گردد) = **50$**
🌐 ترجمه = **25$**
✉️ ساخت هر پیام ناشناس = **50$**

**در چت ناشناس 💬 :**
🪢 وصل رندوم = **5$**
🌁 وصل همشهری = **10$**
🧭 پیشرفته = **20$**"""

    await query.edit_message_text(text, reply_markup=BACK_TO_MAIN, parse_mode="Markdown")


# ====== موسیقی‌یاب ======
async def handle_music(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت جستجوی موسیقی"""
    if context.user_data.get("mode") != "music":
        return

    message = update.message
    user = get_user(update.effective_user.id)

    # بررسی موجودی
    if user["balance"] < 50:
        await message.reply_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 50$",
            reply_markup=BACK_TO_MAIN,
        )
        return

    is_url = message.text and (
        "youtube.com" in message.text
        or "youtu.be" in message.text
        or "instagram.com" in message.text
        or "tiktok.com" in message.text
    )
    is_video = message.video or message.video_note
    is_audio = message.audio or message.voice

    if not (is_url or is_video or is_audio):
        await message.reply_text(
            "👾 یا منبع معتبر نبود، یا آهنگ پیدا نشد", reply_markup=BACK_TO_MAIN
        )
        return

    # کم کردن پول
    user["balance"] -= 50
    user["expenses"].append(f"موسیقی‌یاب: -50$")

    await message.reply_text("🔍 در حال جستجوی آهنگ...")

    audio_file_path = None
    try:
        if is_url:
            ydl_opts = {
                "format": "bestaudio/best",
                "outtmpl": f"downloads/{message.message_id}.%(ext)s",
                "postprocessors": [
                    {"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}
                ],
                "quiet": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(message.text, download=True)
                audio_file_path = (
                    ydl.prepare_filename(info)
                    .replace(".webm", ".mp3")
                    .replace(".m4a", ".mp3")
                )
        else:
            file_id = None
            if message.video:
                file_id = message.video.file_id
                file_name = f"downloads/{message.message_id}.mp4"
            elif message.video_note:
                file_id = message.video_note.file_id
                file_name = f"downloads/{message.message_id}.mp4"
            elif message.audio:
                file_id = message.audio.file_id
                file_name = f"downloads/{message.message_id}.mp3"
            elif message.voice:
                file_id = message.voice.file_id
                file_name = f"downloads/{message.message_id}.ogg"

            new_file = await context.bot.get_file(file_id)
            os.makedirs("downloads", exist_ok=True)
            await new_file.download_to_drive(file_name)
            audio_file_path = file_name

        if audio_file_path and os.path.exists(audio_file_path):
            with open(audio_file_path, "rb") as f:
                result = requests.post(
                    "https://api.audd.io/",
                    data={"api_token": AUDD_TOKEN, "return": "spotify,apple_music"},
                    files={"file": f},
                ).json()

            if result.get("status") == "success" and result.get("result"):
                song = result["result"]
                title = song.get("title", "نامشخص")
                artist = song.get("artist", "نامشخص")

                # ارسال نتیجه به صورت پیام معمولی (نه Inline)
                await message.reply_text(
                    f"🎵 **آهنگ پیدا شد!**\n\n🎤 خواننده: {artist}\n🎧 آهنگ: {title}",
                    parse_mode="Markdown",
                )
                spotify_url = (
                    song.get("spotify", {})
                    .get("external_urls", {})
                    .get("spotify")
                )
                if spotify_url:
                    await message.reply_text(f"🎧 گوش دادن در اسپاتیفای:\n{spotify_url}")
            else:
                # برگشت پول
                user["balance"] += 50
                user["expenses"].append("موسیقی‌یاب (پیدا نشد): +50$")
                await message.reply_text(
                    "👾 متاسفانه پیدا نشد", reply_markup=BACK_TO_MAIN
                )

            if os.path.exists(audio_file_path):
                os.remove(audio_file_path)
    except Exception as e:
        # برگشت پول در صورت خطا
        user["balance"] += 50
        user["expenses"].append("موسیقی‌یاب (خطا): +50$")
        await message.reply_text(
            "👾 یا منبع معتبر نبود، یا آهنگ پیدا نشد", reply_markup=BACK_TO_MAIN
        )
        logger.error(f"Music error: {e}")


# ====== مترجم ======
async def translate_waiting(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """دریافت متن برای ترجمه"""
    if context.user_data.get("mode") != "translate_waiting":
        return

    context.user_data["translate_text"] = update.message.text

    # کیبورد زبان‌ها
    buttons = []
    row = []
    for code, name in LANGUAGES.items():
        row.append(InlineKeyboardButton(name, callback_data=f"lang_src_{code}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")])

    await update.message.reply_text(
        "👾 زبان متن خود چیست؟", reply_markup=InlineKeyboardMarkup(buttons)
    )
    return TRANSLATE_SOURCE


async def translate_source(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انتخاب زبان مبدا"""
    query = update.callback_query
    await query.answer()

    if query.data == "main_menu":
        await query.edit_message_text(
            "👾 سلام! خیلی خوش اومدی لطفا انتخاب کن:",
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return ConversationHandler.END

    src_code = query.data.replace("lang_src_", "")
    context.user_data["src_lang"] = src_code

    # کیبورد زبان مقصد
    buttons = []
    row = []
    for code, name in LANGUAGES.items():
        if code != src_code:
            row.append(InlineKeyboardButton(name, callback_data=f"lang_tgt_{code}"))
            if len(row) == 2:
                buttons.append(row)
                row = []
    if row:
        buttons.append(row)
    buttons.append([InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")])

    await query.edit_message_text(
        "👾 حالا به چه زبونی تبدیل می‌کنی؟",
        reply_markup=InlineKeyboardMarkup(buttons),
    )
    return TRANSLATE_TARGET


async def translate_target(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انجام ترجمه"""
    query = update.callback_query
    await query.answer()

    if query.data == "main_menu":
        await query.edit_message_text(
            "👾 سلام! خیلی خوش اومدی لطفا انتخاب کن:",
            reply_markup=MAIN_MENU_KEYBOARD,
        )
        return ConversationHandler.END

    user = get_user(query.from_user.id)

    # بررسی موجودی
    if user["balance"] < 25:
        await query.edit_message_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 25$",
            reply_markup=BACK_TO_MAIN,
        )
        return ConversationHandler.END

    tgt_code = query.data.replace("lang_tgt_", "")
    src_code = context.user_data.get("src_lang", "auto")
    text = context.user_data.get("translate_text", "")

    # کم کردن پول
    user["balance"] -= 25
    user["expenses"].append("ترجمه: -25$")

    try:
        from googletrans import Translator as GTranslator

        translator = GTranslator()
        result = translator.translate(text, src=src_code, dest=tgt_code)

        src_name = LANGUAGES.get(src_code, "نامشخص")
        tgt_name = LANGUAGES.get(tgt_code, "نامشخص")

        await query.edit_message_text(
            f"🌐 **ترجمه**\n\n"
            f"📝 متن: {text}\n"
            f"🔤 از {src_name} به {tgt_name}\n\n"
            f"📋 نتیجه: {result.text}",
            reply_markup=BACK_TO_MAIN,
            parse_mode="Markdown",
        )
    except Exception as e:
        # برگشت پول
        user["balance"] += 25
        user["expenses"].append("ترجمه (خطا): +25$")
        await query.edit_message_text(
            "❌ خطا در ترجمه. دوباره تلاش کن.", reply_markup=BACK_TO_MAIN
        )

    return ConversationHandler.END


# ====== پیام ناشناس ======
async def show_anonymous_msg_menu(query):
    """منوی پیام ناشناس"""
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("➕️ ساخت چت", callback_data="create_room")],
            [InlineKeyboardButton("✅️ ورود چت", callback_data="enter_room")],
            [InlineKeyboardButton("🛄 دیدن چت های من", callback_data="view_messages")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")],
        ]
    )
    await query.edit_message_text("✉️ **پیام ناشناس**", reply_markup=keyboard, parse_mode="Markdown")


async def create_room(query):
    """ساخت اتاق پیام ناشناس"""
    user = get_user(query.from_user.id)

    if user["balance"] < 50:
        await query.edit_message_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 50$",
            reply_markup=BACK_TO_MAIN,
        )
        return

    user["balance"] -= 50
    user["expenses"].append("ساخت پیام ناشناس: -50$")

    room_code = generate_code(5, string.ascii_letters)
    view_code = generate_code(2, string.ascii_lowercase) + generate_code(
        3, string.digits
    )

    anonymous_rooms[room_code] = {
        "owner": query.from_user.id,
        "view_code": view_code,
        "messages": [],
    }

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_msg")]]
    )

    await query.edit_message_text(
        f"👾 اتاق شما ساخته شد !\n\n"
        f"رمز اتاق شما 🔑 : `{room_code}`\n"
        f"رمز برای دیدن پیام ها 🔑 : `{view_code}`",
        reply_markup=keyboard,
        parse_mode="Markdown",
    )


async def enter_room_start(query):
    """شروع ورود به اتاق"""
    await query.edit_message_text(
        "👾 رمز رو وارد کن :", reply_markup=BACK_TO_MAIN
    )
    context.user_data["mode"] = "entering_room"


async def handle_enter_room(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ورود به اتاق و ارسال پیام"""
    if context.user_data.get("mode") != "entering_room":
        return

    room_code = update.message.text.strip()

    if room_code not in anonymous_rooms:
        await update.message.reply_text(
            "❌ اتاقی با این رمز پیدا نشد!", reply_markup=BACK_TO_MAIN
        )
        context.user_data["mode"] = None
        return

    context.user_data["current_room"] = room_code
    context.user_data["mode"] = "sending_anonymous_msg"

    await update.message.reply_text(
        "👾 پیام خود را بنویسید (فقط متن):", reply_markup=BACK_TO_MAIN
    )


async def handle_anonymous_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره پیام ناشناس"""
    if context.user_data.get("mode") != "sending_anonymous_msg":
        return

    room_code = context.user_data.get("current_room")
    if not room_code or room_code not in anonymous_rooms:
        await update.message.reply_text(
            "❌ خطا! لطفا دوباره تلاش کن.", reply_markup=MAIN_MENU_KEYBOARD
        )
        context.user_data["mode"] = None
        return

    message_text = update.message.text
    anonymous_rooms[room_code]["messages"].append(
        {
            "text": message_text,
            "date": datetime.now().isoformat(),
            "sender_id": update.effective_user.id,
        }
    )

    context.user_data["mode"] = None
    context.user_data["current_room"] = None

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_msg")]]
    )
    await update.message.reply_text(
        "👾 پیام شما وارد شد ✅️ می‌توانید گزینه برگشت رو بزنید",
        reply_markup=keyboard,
    )


async def view_messages_start(query):
    """شروع مشاهده پیام‌ها"""
    await query.edit_message_text(
        "👾 رمزی که شامل حروف و عدد بود را وارد کنید", reply_markup=BACK_TO_MAIN
    )
    context.user_data["mode"] = "viewing_messages"


async def handle_view_messages(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """نمایش پیام‌های ناشناس"""
    if context.user_data.get("mode") != "viewing_messages":
        return

    view_code = update.message.text.strip()
    context.user_data["mode"] = None

    # پیدا کردن اتاق با کد مشاهده
    found_room = None
    for room_code, room_data in anonymous_rooms.items():
        if room_data["view_code"] == view_code:
            found_room = room_data
            break

    if not found_room:
        await update.message.reply_text(
            "❌ اتاقی با این رمز پیدا نشد!", reply_markup=BACK_TO_MAIN
        )
        return

    messages = found_room["messages"]
    if not messages:
        await update.message.reply_text(
            "👾 پیامی وجود ندارد!", reply_markup=BACK_TO_MAIN
        )
        return

    text = "👾 **پیام‌های شما:**\n\n"
    for i, msg in enumerate(messages, 1):
        date = datetime.fromisoformat(msg["date"]).strftime("%Y/%m/%d %H:%M")
        text += f"{i}. {msg['text']}\n   📅 {date}\n\n"

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_msg")]]
    )
    await update.message.reply_text(
        "👾 وارد شدی ✅️\n\n" + text, reply_markup=keyboard, parse_mode="Markdown"
    )


# ====== چت ناشناس ======
async def show_anonymous_chat_menu(query):
    """منوی چت ناشناس"""
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("🪢 وصل شدن رندوم", callback_data="chat_random")],
            [InlineKeyboardButton("🌁 وصل شدن همشهری", callback_data="chat_city")],
            [InlineKeyboardButton("🧭 پیشرفته", callback_data="chat_advanced")],
            [InlineKeyboardButton("🆔 پروفایل ناشناس", callback_data="chat_profile")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="main_menu")],
        ]
    )
    await query.edit_message_text("💬 **چت ناشناس**", reply_markup=keyboard, parse_mode="Markdown")


async def chat_random_gender(query):
    """انتخاب جنسیت برای وصل رندوم"""
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👧🏻 دختر", callback_data="random_girl")],
            [InlineKeyboardButton("👦🏻 پسر", callback_data="random_boy")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_chat")],
        ]
    )
    await query.edit_message_text("🪢 جنسیت مورد نظر:", reply_markup=keyboard)


async def chat_random_search(query, gender):
    """جستجوی رندوم"""
    user = get_user(query.from_user.id)

    if user["balance"] < 5:
        await query.edit_message_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 5$",
            reply_markup=BACK_TO_MAIN,
        )
        return

    user["balance"] -= 5
    user["expenses"].append("وصل رندوم: -5$")

    await query.edit_message_text("👾 در حال جستجو ...")

    # جستجو در صف
    for i, waiting in enumerate(chat_queue):
        if waiting["user_id"] != query.from_user.id and waiting["gender"] == gender:
            # پیدا شد!
            matched_user = chat_queue.pop(i)
            partner_id = matched_user["user_id"]

            # ایجاد چت
            chat_id = generate_code(8, string.ascii_letters + string.digits)
            active_chats[query.from_user.id] = partner_id
            active_chats[partner_id] = query.from_user.id

            # نمایش پروفایل طرف مقابل
            partner = get_user(partner_id)
            profile_text = format_chat_profile(partner_id)

            await query.edit_message_text(
                f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{profile_text}",
                parse_mode="Markdown",
                reply_markup=BACK_TO_MAIN,
            )

            # اطلاع به طرف مقابل
            user_profile = format_chat_profile(query.from_user.id)
            try:
                await context.bot.send_message(
                    partner_id,
                    f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{user_profile}",
                    parse_mode="Markdown",
                    reply_markup=BACK_TO_MAIN,
                )
            except:
                pass
            return

    # در صف انتظار
    chat_queue.append({"user_id": query.from_user.id, "gender": gender})
    await query.edit_message_text(
        "👾 در صف انتظار هستی...\n⏳ منتظر بمون تا یه نفر پیدا بشه",
        reply_markup=BACK_TO_MAIN,
    )


async def chat_city_gender(query):
    """انتخاب جنسیت برای وصل همشهری"""
    context.user_data["chat_mode"] = "city"
    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👧🏻 دختر", callback_data="city_girl")],
            [InlineKeyboardButton("👦🏻 پسر", callback_data="city_boy")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_chat")],
        ]
    )
    await query.edit_message_text("🌁 جنسیت مورد نظر:", reply_markup=keyboard)


async def chat_city_search(query, gender):
    """جستجوی همشهری"""
    user = get_user(query.from_user.id)
    user_city = user.get("profile_city")

    if not user_city:
        await query.edit_message_text(
            "❌ ابتدا باید پروفایل ناشناس خود را تکمیل کنی!",
            reply_markup=BACK_TO_MAIN,
        )
        return

    if user["balance"] < 10:
        await query.edit_message_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 10$",
            reply_markup=BACK_TO_MAIN,
        )
        return

    user["balance"] -= 10
    user["expenses"].append("وصل همشهری: -10$")

    await query.edit_message_text("👾 در حال جستجو ...")

    for i, waiting in enumerate(chat_queue):
        waiting_user = get_user(waiting["user_id"])
        if (
            waiting["user_id"] != query.from_user.id
            and waiting["gender"] == gender
            and waiting_user.get("profile_city") == user_city
        ):
            matched_user = chat_queue.pop(i)
            partner_id = matched_user["user_id"]

            active_chats[query.from_user.id] = partner_id
            active_chats[partner_id] = query.from_user.id

            partner_profile = format_chat_profile(partner_id)
            await query.edit_message_text(
                f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{partner_profile}",
                parse_mode="Markdown",
                reply_markup=BACK_TO_MAIN,
            )

            user_profile = format_chat_profile(query.from_user.id)
            try:
                await context.bot.send_message(
                    partner_id,
                    f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{user_profile}",
                    parse_mode="Markdown",
                    reply_markup=BACK_TO_MAIN,
                )
            except:
                pass
            return

    chat_queue.append({"user_id": query.from_user.id, "gender": gender})
    await query.edit_message_text(
        "👾 در صف انتظار هستی...\n⏳ منتظر بمون تا همشهری پیدا بشه",
        reply_markup=BACK_TO_MAIN,
    )


async def chat_advanced_start(query):
    """شروع پیشرفته - انتخاب شهر"""
    await query.edit_message_text("👾 شهر ؟", reply_markup=create_city_keyboard())
    return CHAT_ADVANCED_CITY


async def chat_advanced_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انتخاب شهر در پیشرفته"""
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_chat_menu":
        await show_anonymous_chat_menu(query)
        return ConversationHandler.END

    city = query.data.replace("city_", "")
    context.user_data["chat_advanced_city"] = city

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👦🏻 پسر", callback_data="advanced_boy")],
            [InlineKeyboardButton("👧🏻 دختر", callback_data="advanced_girl")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="back_to_chat_menu")],
        ]
    )
    await query.edit_message_text("👾 جنسیت ؟", reply_markup=keyboard)
    return CHAT_ADVANCED_GENDER


async def chat_advanced_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """انتخاب جنسیت در پیشرفته"""
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_chat_menu":
        await show_anonymous_chat_menu(query)
        return ConversationHandler.END

    context.user_data["chat_advanced_gender"] = query.data.replace("advanced_", "")

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("۱۰ تا ۱۵", callback_data="age_10_15")],
            [InlineKeyboardButton("۱۵ تا ۱۸", callback_data="age_15_18")],
            [InlineKeyboardButton("۱۸ تا ۲۰", callback_data="age_18_20")],
            [InlineKeyboardButton("۲۱ تا ۲۸", callback_data="age_21_28")],
            [InlineKeyboardButton("۲۸ تا ۳۵", callback_data="age_28_35")],
            [InlineKeyboardButton("۳۶ تا ۴۰", callback_data="age_36_40")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="back_to_chat_menu")],
        ]
    )
    await query.edit_message_text("👾 سن ؟", reply_markup=keyboard)
    return CHAT_ADVANCED_AGE


async def chat_advanced_search(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """جستجوی پیشرفته"""
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_chat_menu":
        await show_anonymous_chat_menu(query)
        return ConversationHandler.END

    user = get_user(query.from_user.id)

    if user["balance"] < 20:
        await query.edit_message_text(
            f"❌ موجودی شما کافی نیست!\n💰 موجودی: {user['balance']}$\n💲 هزینه: 20$",
            reply_markup=BACK_TO_MAIN,
        )
        return ConversationHandler.END

    age_range = query.data.replace("age_", "").replace("_", " تا ")
    city = context.user_data.get("chat_advanced_city")
    gender = context.user_data.get("chat_advanced_gender")

    user["balance"] -= 20
    user["expenses"].append("پیشرفته: -20$")

    await query.edit_message_text("👾 در حال جستجو ...")

    # تعیین محدوده سنی
    age_map = {
        "10_15": (10, 15),
        "15_18": (15, 18),
        "18_20": (18, 20),
        "21_28": (21, 28),
        "28_35": (28, 35),
        "36_40": (36, 40),
    }
    min_age, max_age = age_map.get(query.data.replace("age_", ""), (10, 40))

    for i, waiting in enumerate(chat_queue):
        waiting_user = get_user(waiting["user_id"])
        waiting_age = waiting_user.get("profile_age")
        waiting_city = waiting_user.get("profile_city")

        if (
            waiting["user_id"] != query.from_user.id
            and waiting["gender"] == gender
            and waiting_city == city
            and waiting_age
            and min_age <= waiting_age <= max_age
        ):
            matched_user = chat_queue.pop(i)
            partner_id = matched_user["user_id"]

            active_chats[query.from_user.id] = partner_id
            active_chats[partner_id] = query.from_user.id

            partner_profile = format_chat_profile(partner_id)
            await query.edit_message_text(
                f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{partner_profile}",
                parse_mode="Markdown",
                reply_markup=BACK_TO_MAIN,
            )

            user_profile = format_chat_profile(query.from_user.id)
            try:
                await context.bot.send_message(
                    partner_id,
                    f"👾 وصل شدید ✅️\n\n👤 **پروفایل طرف مقابل:**\n{user_profile}",
                    parse_mode="Markdown",
                    reply_markup=BACK_TO_MAIN,
                )
            except:
                pass
            return ConversationHandler.END

    chat_queue.append(
        {
            "user_id": query.from_user.id,
            "gender": gender,
            "city": city,
            "age_range": (min_age, max_age),
        }
    )
    await query.edit_message_text(
        "👾 در صف انتظار هستی...\n⏳ منتظر بمون تا یه نفر با این مشخصات پیدا بشه",
        reply_markup=BACK_TO_MAIN,
    )
    return ConversationHandler.END


def format_chat_profile(user_id):
    """فرمت کردن پروفایل برای نمایش در چت ناشناس"""
    user = get_user(user_id)
    name = user.get("profile_name", "نامشخص")
    gender_map = {"boy": "پسر 👦🏻", "girl": "دختر 👧🏻"}
    gender = gender_map.get(user.get("profile_gender"), "نامشخص")
    city = user.get("profile_city", "نامشخص")
    age = user.get("profile_age", "نامشخص")

    return (
        f"🏷 نام: {name}\n"
        f"♂️♀️ جنسیت: {gender}\n"
        f"🌁 شهر: {city}\n"
        f"🎂 سن: {age}"
    )


# ====== پروفایل ناشناس ======
async def chat_profile_start(query):
    """شروع تنظیم پروفایل ناشناس"""
    await query.edit_message_text(
        "👾 **پروفایل ناشناس**\n\n"
        "👾 فقط باید شامل ۱۱ حرف باشه و فارسی باشه\n"
        "عدد نداشته باشه، استیکر نداشته باشه\n\n"
        "🏷 اسم خود را وارد کنید:",
        reply_markup=BACK_TO_MAIN,
        parse_mode="Markdown",
    )
    return CHAT_PROFILE_NAME


async def chat_profile_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره نام پروفایل ناشناس"""
    name = update.message.text.strip()

    # اعتبارسنجی
    if len(name) > 11 or not all("\u0600" <= c <= "\u06FF" or c == " " for c in name):
        await update.message.reply_text(
            "❌ نام باید حداکثر ۱۱ حرف فارسی باشد و عدد نداشته باشد. دوباره تلاش کن:",
            reply_markup=BACK_TO_MAIN,
        )
        return CHAT_PROFILE_NAME

    context.user_data["profile_name"] = name

    keyboard = InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("👧🏻 دختر", callback_data="profile_girl")],
            [InlineKeyboardButton("👦🏻 پسر", callback_data="profile_boy")],
            [InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_chat")],
        ]
    )
    await update.message.reply_text("♂️♀️ جنسیت:", reply_markup=keyboard)
    return CHAT_PROFILE_GENDER


async def chat_profile_gender(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره جنسیت پروفایل ناشناس"""
    query = update.callback_query
    await query.answer()

    if query.data == "anonymous_chat":
        await show_anonymous_chat_menu(query)
        return ConversationHandler.END

    context.user_data["profile_gender"] = query.data.replace("profile_", "")

    await query.edit_message_text("🌁 شهر:", reply_markup=create_city_keyboard())
    return CHAT_PROFILE_CITY


async def chat_profile_city(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره شهر پروفایل ناشناس"""
    query = update.callback_query
    await query.answer()

    if query.data == "back_to_chat_menu":
        await show_anonymous_chat_menu(query)
        return ConversationHandler.END

    context.user_data["profile_city"] = query.data.replace("city_", "")

    await query.edit_message_text(
        "👾 لطفا سن خودتون رو به فارسی بدون هیچ چیز اضافه ای بنویسید "
        "و فقط سن ۱۰ تا ۴۰ مجاز است !",
        reply_markup=BACK_TO_MAIN,
    )
    return CHAT_PROFILE_AGE


async def chat_profile_age(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """ذخیره سن پروفایل ناشناس"""
    text = update.message.text.strip()

    # تبدیل اعداد فارسی به انگلیسی
    persian_nums = "۰۱۲۳۴۵۶۷۸۹"
    english_nums = "0123456789"
    trans_table = str.maketrans(persian_nums, english_nums)
    text = text.translate(trans_table)

    try:
        age = int(text)
        if age < 10 or age > 40:
            raise ValueError
    except:
        await update.message.reply_text(
            "❌ سن باید فقط عدد بین ۱۰ تا ۴۰ باشد. دوباره تلاش کن:",
            reply_markup=BACK_TO_MAIN,
        )
        return CHAT_PROFILE_AGE

    # ذخیره نهایی
    user = get_user(update.effective_user.id)
    user["profile_name"] = context.user_data.get("profile_name")
    user["profile_gender"] = context.user_data.get("profile_gender")
    user["profile_city"] = context.user_data.get("profile_city")
    user["profile_age"] = age

    profile = format_chat_profile(update.effective_user.id)

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("⏪ برگشت", callback_data="anonymous_chat")]]
    )
    await update.message.reply_text(
        f"✅ پروفایل ناشناس شما ثبت شد:\n\n{profile}", reply_markup=keyboard
    )
    return ConversationHandler.END


# ====== برنامه اصلی ======
def main():
    app = Application.builder().token(TOKEN).build()

    # Handler های اصلی
    app.add_handler(CommandHandler("start", start))
    app.add_handler(
        CallbackQueryHandler(
            main_menu_handler,
            pattern="^(main_menu|music|profile|translate|anonymous_msg|expenses_list|daily_money|set_username)$",
        )
    )

    # Handler منوی چت ناشناس
    app.add_handler(
        CallbackQueryHandler(show_anonymous_chat_menu, pattern="^anonymous_chat$")
    )
    app.add_handler(
        CallbackQueryHandler(chat_random_gender, pattern="^chat_random$")
    )
    app.add_handler(
        CallbackQueryHandler(chat_city_gender, pattern="^chat_city$")
    )

    # وصل رندوم
    app.add_handler(
        CallbackQueryHandler(
            lambda u, c: chat_random_search(u, "girl"), pattern="^random_girl$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            lambda u, c: chat_random_search(u, "boy"), pattern="^random_boy$"
        )
    )

    # وصل همشهری
    app.add_handler(
        CallbackQueryHandler(
            lambda u, c: chat_city_search(u, "girl"), pattern="^city_girl$"
        )
    )
    app.add_handler(
        CallbackQueryHandler(
            lambda u, c: chat_city_search(u, "boy"), pattern="^city_boy$"
        )
    )

    # ConversationHandler پیشرفته
    advanced_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(chat_advanced_start, pattern="^chat_advanced$")
        ],
        states={
            CHAT_ADVANCED_CITY: [
                CallbackQueryHandler(chat_advanced_city, pattern="^(city_|back_to_chat_menu)")
            ],
            CHAT_ADVANCED_GENDER: [
                CallbackQueryHandler(chat_advanced_gender, pattern="^(advanced_|back_to_chat_menu)")
            ],
            CHAT_ADVANCED_AGE: [
                CallbackQueryHandler(chat_advanced_search, pattern="^(age_|back_to_chat_menu)")
            ],
        },
        fallbacks=[
            CallbackQueryHandler(show_anonymous_chat_menu, pattern="^back_to_chat_menu$")
        ],
    )
    app.add_handler(advanced_conv)

    # ConversationHandler پروفایل ناشناس
    profile_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(chat_profile_start, pattern="^chat_profile$")
        ],
        states={
            CHAT_PROFILE_NAME: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, chat_profile_name)
            ],
            CHAT_PROFILE_GENDER: [
                CallbackQueryHandler(chat_profile_gender, pattern="^(profile_|anonymous_chat)")
            ],
            CHAT_PROFILE_CITY: [
                CallbackQueryHandler(chat_profile_city, pattern="^(city_|back_to_chat_menu)")
            ],
            CHAT_PROFILE_AGE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, chat_profile_age)
            ],
        },
        fallbacks=[
            CallbackQueryHandler(show_anonymous_chat_menu, pattern="^back_to_chat_menu$"),
            CallbackQueryHandler(show_anonymous_chat_menu, pattern="^anonymous_chat$"),
        ],
    )
    app.add_handler(profile_conv)

    # Handler های پیام ناشناس
    app.add_handler(
        CallbackQueryHandler(show_anonymous_msg_menu, pattern="^anonymous_msg$")
    )
    app.add_handler(CallbackQueryHandler(create_room, pattern="^create_room$"))
    app.add_handler(CallbackQueryHandler(enter_room_start, pattern="^enter_room$"))
    app.add_handler(
        CallbackQueryHandler(view_messages_start, pattern="^view_messages$")
    )

    # Handler های نام کاربری
    app.add_handler(
        CallbackQueryHandler(set_username_handler, pattern="^set_username$")
    )

    # ConversationHandler مترجم
    translate_conv = ConversationHandler(
        entry_points=[
            CallbackQueryHandler(main_menu_handler, pattern="^translate$")
        ],
        states={
            TRANSLATE_TEXT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, translate_waiting)
            ],
            TRANSLATE_SOURCE: [
                CallbackQueryHandler(translate_source, pattern="^(lang_src_|main_menu)")
            ],
            TRANSLATE_TARGET: [
                CallbackQueryHandler(translate_target, pattern="^(lang_tgt_|main_menu)")
            ],
        },
        fallbacks=[
            CallbackQueryHandler(main_menu_handler, pattern="^main_menu$")
        ],
    )
    app.add_handler(translate_conv)

    # Handler موسیقی
    app.add_handler(
        MessageHandler(
            filters.TEXT | filters.VIDEO | filters.VIDEO_NOTE | filters.AUDIO | filters.VOICE,
            handle_music,
        )
    )

    # Handler های عمومی برای حالت‌های مختلف
    app.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, handle_general_message)
    )

    os.makedirs("downloads", exist_ok=True)
    print("🤖 ربات شروع به کار کرد!")
    app.run_polling()


async def handle_general_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """مدیریت پیام‌های عمومی بر اساس حالت فعلی"""
    mode = context.user_data.get("mode")

    if mode == "setting_username":
        await handle_username(update, context)
    elif mode == "entering_room":
        await handle_enter_room(update, context)
    elif mode == "sending_anonymous_msg":
        await handle_anonymous_message(update, context)
    elif mode == "viewing_messages":
        await handle_view_messages(update, context)
    else:
        await update.message.reply_text(
            "👾 لطفا از منوی اصلی انتخاب کن:", reply_markup=MAIN_MENU_KEYBOARD
        )


if __name__ == "__main__":
    main()