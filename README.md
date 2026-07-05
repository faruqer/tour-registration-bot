# Trova Hiking Telegram Bot

Telegram bot for **Trova Tours & Travel** event registration. Users register for hiking trips, pick a destination and seat, submit payment proof, and receive a branded entry card after admin approval.

## Features

- Event registration with validation (name, gender, phone, address, seat)
- Destination selection (Wenchi, Langano, Bishoftu, and more)
- Per-destination seat booking (21 seats each)
- Payment proof submission (`/pay`) with photo, document, or reference text
- Admin payment verification with approve/reject buttons
- Branded registration card generation from `image.png`
- JSON file storage for all registrations
- Tap-to-copy payment account numbers in Telegram

---

## Pre-deploy checklist

Before going live, complete these steps:

### 1. `.env` file (required)

Copy `.env.example` to `.env` and fill in:

```env
TELEGRAM_BOT_TOKEN=your_token_from_botfather
ADMIN_TELEGRAM_IDS=123456789
ADMIN_USERNAME=@YourAdminUsername
```

| Variable | How to get it |
|----------|----------------|
| `TELEGRAM_BOT_TOKEN` | Create a bot with [@BotFather](https://t.me/BotFather) |
| `ADMIN_TELEGRAM_IDS` | Message [@userinfobot](https://t.me/userinfobot) for your numeric ID. Multiple admins: `123,456` |
| `ADMIN_USERNAME` | Your public Telegram @username for support |

**Never commit `.env` to git.** It is already in `.gitignore`.

### 2. `config.py` (required)

Replace all placeholder values with real details:

```python
CBE_ACCOUNT = "1000123456789"
TELEBIRR_ACCOUNT = "0912345678"
ACCOUNT_NAME = "Anwar Ahmed"
CONTACT_PHONE_1 = "+251912345678"
CONTACT_PHONE_2 = "+251987654321"
```

These appear in welcome messages, payment instructions, and on registration cards.

### 3. `image.png` (required)

Ensure `image.png` (Trova logo template) is in the project root. Cards cannot be generated without it.

### 4. Back up registration data

Registrations are stored in `data/registrations.json`. Back this file up regularly — it is not in git.

### 5. Run only one bot instance

Do not run the bot in two places at once (e.g. your PC and a VPS). Telegram polling allows only one active connection per bot token.

---

## Local setup

**Requirements:** Python 3.10+

```powershell
# Clone or copy the project folder, then:
cd "d:\code\for others\Anwar wenchi"

python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt

copy .env.example .env
# Edit .env with your token and admin IDs

python bot.py
```

On Linux/macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python bot.py
```

On startup, the bot logs **Deploy check** warnings for any missing configuration.

---

## Deploy on a VPS (Linux)

### Option A — systemd (recommended)

```bash
# On your server
sudo apt update && sudo apt install -y python3 python3-venv
cd /opt/trova-bot
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Create .env and edit config.py as above
nano .env
nano config.py
```

Create `/etc/systemd/system/trova-bot.service`:

```ini
[Unit]
Description=Trova Hiking Telegram Bot
After=network.target

[Service]
Type=simple
User=www-data
WorkingDirectory=/opt/trova-bot
ExecStart=/opt/trova-bot/.venv/bin/python bot.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable trova-bot
sudo systemctl start trova-bot
sudo systemctl status trova-bot
sudo journalctl -u trova-bot -f
```

### Option B — Windows server

Run in PowerShell or Task Scheduler:

```powershell
cd "C:\path\to\trova-bot"
.venv\Scripts\python bot.py
```

Use Task Scheduler to restart on failure and run at boot.

---

## Bot commands

### Users

| Command | Description |
|---------|-------------|
| `/start` | Welcome message and event info |
| `/register` | Start registration |
| `/pay` | Submit payment proof |
| `/mystatus` | Check registration and payment status |
| `/mycard` | Get entry card (after payment verified) |
| `/cancel` | Cancel registration or payment in progress |
| `/help` | List commands |

### Admins

| Command | Description |
|---------|-------------|
| `/pending` | List payments awaiting review |
| `/verify <registration_id>` | Approve a payment |
| `/reject <registration_id> [reason]` | Reject a payment |

Admins also receive inline **Approve / Reject** buttons when users submit payment.

---

## Project structure

```
├── bot.py              # Main bot logic
├── config.py           # Messages, destinations, payment details
├── storage.py          # JSON persistence
├── validators.py       # Input validation
├── card_generator.py   # Entry card image generation
├── image.png           # Card template (Trova logo)
├── requirements.txt
├── .env                # Secrets (not in git)
├── .env.example
└── data/
    ├── registrations.json   # All registrations (not in git)
    └── cards/               # Generated entry cards (not in git)
```

---

## Customization

| What | Where |
|------|--------|
| Bot token & admins | `.env` |
| Payment accounts & phones | `config.py` |
| Destinations list | `config.py` → `DESTINATIONS` |
| Total seats per trip | `config.py` → `TOTAL_SEATS` |
| Welcome / payment messages | `config.py` |
| Social links | `config.py` → `TELEGRAM_CHANNEL_URL`, `INSTAGRAM_URL` |
| Card layout | `card_generator.py` |
| Card background | `image.png` |

---

## Troubleshooting

**Bot does not respond**
- Check `TELEGRAM_BOT_TOKEN` in `.env`
- Ensure only one instance is running
- Check logs for errors

**Payments cannot be verified**
- Set `ADMIN_TELEGRAM_IDS` in `.env` to your numeric Telegram user ID
- Restart the bot after editing `.env`

**Card generation fails**
- Confirm `image.png` exists in the project root
- Confirm `Pillow` is installed: `pip install -r requirements.txt`

**Seat shows as taken incorrectly**
- Edit `data/registrations.json` carefully, or remove the seat from `taken_seats` for that destination

---

## Security notes

- Keep `.env` private — it contains your bot token
- Do not share admin user IDs publicly
- Back up `data/registrations.json` before manual edits
- For production at scale, consider moving from JSON to a database

---

## License

Private project for Trova Tours & Travel.
