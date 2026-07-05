import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CARDS_DIR = DATA_DIR / "cards"
REGISTRATIONS_FILE = DATA_DIR / "registrations.json"
CARD_TEMPLATE = BASE_DIR / "image.png"

# Bot token and admin IDs are loaded from the .env file in the project root.
# Copy .env.example to .env and set:
#   TELEGRAM_BOT_TOKEN   — from @BotFather
#   ADMIN_TELEGRAM_IDS   — comma-separated Telegram user IDs (get yours from @userinfobot)
#   ADMIN_USERNAME       — Telegram @username shown in the welcome message
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")

_admin_ids_raw = os.getenv("ADMIN_TELEGRAM_IDS", "")
ADMIN_TELEGRAM_IDS: set[int] = {
    int(value.strip())
    for value in _admin_ids_raw.split(",")
    if value.strip().isdigit()
}

ADMIN_USERNAME = os.getenv("ADMIN_USERNAME", "@Insert_Admin_Username")

PAYMENT_STATUSES = ("pending", "submitted", "verified", "rejected")

TOTAL_SEATS = 21
MIN_NAME_LENGTH = 2
MAX_NAME_LENGTH = 100
MAX_ADDRESS_LENGTH = 300

DESTINATIONS = (
    "Wenchi",
    "Langano",
    "Bishoftu",
    "Gulele Botanical Garden",
    "Ziway",
    "Portuguese Bridge",
)

# Payment & contact details — tap-to-copy numbers use <code> tags in messages
CBE_ACCOUNT = "1000568567165"
TELEBIRR_ACCOUNT = "0956464379"
ACCOUNT_NAME = "Anwar Ahmed"
CONTACT_PHONE_1 = "+251956464379"
CONTACT_PHONE_2 = "+251947735173"

TELEGRAM_CHANNEL_URL = "https://t.me/Trova_hiking"
INSTAGRAM_HANDLE = "@Trova_hiking"
INSTAGRAM_URL = "https://www.instagram.com/Trova_hiking"

PAYMENT_BLOCK = """
<b>💳 Payment Information</b>
<b>CBE:</b> <code>{cbe}</code>
<b>Telebirr:</b> <code>{telebirr}</code>
<b>Account Name:</b> {account_name}
""".format(
    cbe=CBE_ACCOUNT,
    telebirr=TELEBIRR_ACCOUNT,
    account_name=ACCOUNT_NAME,
)

WELCOME_MESSAGE = """
<b>Welcome to the Trova Hiking Bot!</b>

Your gateway to adventure, nature, and community. Use this bot to register for our upcoming trips, secure your spots, and stay updated on all our adventures!

<b>✨ What We Do</b>
Every trip is a unique experience. Join us for:
Hiking 🏔️ | Networking 🤝 | Games 🎲 | Campfires &amp; Picnics 🧺 | Good vibes only ✨

<b>📝 How to Register for the Current Trip</b>
• Click /register to start filling out your details.
• Select your upcoming destination from the menu.
• Transfer the registration fee to one of the accounts below.
• Send a screenshot of your payment receipt directly to this bot (or to our admin).
⚠️ <b>Slots for each trip are limited!</b> Secure your spot early.

{payment_block}

<b>🌐 Join Our Community</b>
Don't miss out on photos, future trip announcements, and community updates!
<b>Telegram Channel:</b> <a href="{telegram_channel}">Trova Hiking</a>
<b>Instagram:</b> <a href="{instagram_url}">{instagram_handle}</a>

<b>📞 Contact &amp; Support</b>
Need help or have questions about our next destination?
<b>Phone:</b> <code>{phone_1}</code> / <code>{phone_2}</code>
<b>Admin Support:</b> {admin_username}
""".format(
    payment_block=PAYMENT_BLOCK.strip(),
    telegram_channel=TELEGRAM_CHANNEL_URL,
    instagram_url=INSTAGRAM_URL,
    instagram_handle=INSTAGRAM_HANDLE,
    phone_1=CONTACT_PHONE_1,
    phone_2=CONTACT_PHONE_2,
    admin_username=ADMIN_USERNAME,
)

ANNOUNCEMENT_MESSAGE = """
<b>Join our channels for announcements</b> 📢

All event updates and announcements will be posted on these channels.
Please join so you don't miss anything!

<b>Telegram:</b> <a href="{telegram_channel}">Trova Hiking</a>
<b>Instagram:</b> <a href="{instagram_url}">{instagram_handle}</a>
""".format(
    telegram_channel=TELEGRAM_CHANNEL_URL,
    instagram_url=INSTAGRAM_URL,
    instagram_handle=INSTAGRAM_HANDLE,
)

PAYMENT_INSTRUCTIONS = """
<b>Payment required</b> 💳

Please transfer your payment to one of the accounts below, then submit your proof with /pay.

<b>CBE:</b> <code>{cbe}</code>
<b>Telebirr:</b> <code>{telebirr}</code>
<b>Account Name:</b> {account_name}

You can send:
• A payment screenshot (photo)
• A receipt/document
• A payment link or transaction reference number

An admin will verify your payment. Your registration card will be sent after approval.
""".format(
    cbe=CBE_ACCOUNT,
    telebirr=TELEBIRR_ACCOUNT,
    account_name=ACCOUNT_NAME,
)

# Keep alias for any legacy references
EVENT_MESSAGE = WELCOME_MESSAGE


def deployment_warnings() -> list[str]:
    warnings: list[str] = []

    if not TELEGRAM_BOT_TOKEN:
        warnings.append("TELEGRAM_BOT_TOKEN is missing from .env")

    if not ADMIN_TELEGRAM_IDS:
        warnings.append("ADMIN_TELEGRAM_IDS is empty — no one can verify payments.")

    if ADMIN_USERNAME in ("@Insert_Admin_Username", "", "@"):
        warnings.append("Set ADMIN_USERNAME in .env (e.g. @YourUsername).")

    if "xxxx" in CBE_ACCOUNT or "xxxx" in TELEBIRR_ACCOUNT:
        warnings.append("Replace CBE_ACCOUNT and TELEBIRR_ACCOUNT in config.py with real numbers.")

    if "xxxx" in CONTACT_PHONE_1 or "xxxx" in CONTACT_PHONE_2:
        warnings.append("Replace CONTACT_PHONE_1 and CONTACT_PHONE_2 in config.py with real numbers.")

    if not CARD_TEMPLATE.exists():
        warnings.append(f"Card template image missing: {CARD_TEMPLATE.name}")

    return warnings
