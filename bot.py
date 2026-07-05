import logging
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

from config import (
    ADMIN_TELEGRAM_IDS,
    ANNOUNCEMENT_MESSAGE,
    DESTINATIONS,
    INSTAGRAM_URL,
    PAYMENT_INSTRUCTIONS,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHANNEL_URL,
    TOTAL_SEATS,
    WELCOME_MESSAGE,
    deployment_warnings,
)
from card_generator import generate_registration_card
from storage import (
    find_registration_by_user,
    get_taken_seats,
    list_pending_payments,
    reject_payment,
    save_registration,
    submit_payment,
    update_card_path,
    verify_payment,
)
from validators import (
    ValidationError,
    validate_address,
    validate_destination,
    validate_full_name,
    validate_gender,
    validate_payment_proof,
    validate_phone,
    validate_seat_number,
)

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

(
    DESTINATION,
    FULL_NAME,
    GENDER,
    PHONE,
    ADDRESS,
    SEAT,
    PAYMENT_PROOF,
) = range(7)

TOTAL_STEPS = 6


def is_admin(user_id: int) -> bool:
    return user_id in ADMIN_TELEGRAM_IDS


def _payment_status_label(status: str) -> str:
    labels = {
        "pending": "⏳ Pending payment",
        "submitted": "🕐 Awaiting admin verification",
        "verified": "✅ Payment verified",
        "rejected": "❌ Payment rejected",
    }
    return labels.get(status, status)


def _admin_review_keyboard(registration_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton(
                    "✅ Approve",
                    callback_data=f"pay:approve:{registration_id}",
                ),
                InlineKeyboardButton(
                    "❌ Reject",
                    callback_data=f"pay:reject:{registration_id}",
                ),
            ]
        ]
    )


def _ensure_card_path(registration: dict) -> Path:
    card_path = generate_registration_card(
        registration["registration_id"],
        full_name=registration["full_name"],
        seat_number=registration["seat_number"],
        destination=registration.get("destination", ""),
    )
    update_card_path(registration["registration_id"], str(card_path))
    registration["card_path"] = str(card_path)
    return card_path


async def _send_registration_card(
    context: ContextTypes.DEFAULT_TYPE,
    chat_id: int,
    registration: dict,
) -> None:
    card_path = _ensure_card_path(registration)
    caption = (
        "<b>Your registration card</b> ✅\n\n"
        f"Destination: {registration.get('destination', 'N/A')}\n"
        f"Name: {registration['full_name']}\n"
        f"Seat: {registration['seat_number']}\n\n"
        "Payment verified. Show this card at the entrance.\n"
        "You can retrieve it anytime with /mycard."
    )
    with card_path.open("rb") as card_file:
        await context.bot.send_photo(
            chat_id=chat_id,
            photo=card_file,
            caption=caption,
            parse_mode="HTML",
        )


async def _notify_admins_of_payment(
    context: ContextTypes.DEFAULT_TYPE,
    registration: dict,
) -> None:
    if not ADMIN_TELEGRAM_IDS:
        logger.warning("No ADMIN_TELEGRAM_IDS configured; payment review notifications skipped.")
        return

    summary = (
        "<b>New payment submission</b>\n\n"
        f"Destination: {registration.get('destination', 'N/A')}\n"
        f"Name: {registration['full_name']}\n"
        f"Phone: {registration['phone']}\n"
        f"Seat: {registration['seat_number']}\n"
        f"ID: <code>{registration['registration_id']}</code>\n"
    )
    if registration.get("payment_proof_text"):
        summary += f"\nReference: {registration['payment_proof_text']}"

    for admin_id in ADMIN_TELEGRAM_IDS:
        try:
            await context.bot.send_message(
                chat_id=admin_id,
                text=summary + "\n\nReview and verify this payment:",
                parse_mode="HTML",
                reply_markup=_admin_review_keyboard(registration["registration_id"]),
            )

            file_id = registration.get("payment_proof_file_id")
            file_type = registration.get("payment_proof_file_type")
            if file_id and file_type == "photo":
                await context.bot.send_photo(chat_id=admin_id, photo=file_id, caption="Payment screenshot")
            elif file_id and file_type == "document":
                await context.bot.send_document(chat_id=admin_id, document=file_id, caption="Payment receipt")
        except Exception:
            logger.exception("Failed to notify admin %s", admin_id)


def _registration_key(user_id: int) -> str:
    return f"registration_{user_id}"


def _announcement_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [InlineKeyboardButton("Join Telegram Channel", url=TELEGRAM_CHANNEL_URL)],
            [InlineKeyboardButton("Follow on Instagram", url=INSTAGRAM_URL)],
        ]
    )


def _destination_keyboard() -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []

    for destination in DESTINATIONS:
        row.append(
            InlineKeyboardButton(destination, callback_data=f"destination:{destination}")
        )
        if len(row) == 2:
            rows.append(row)
            row = []

    if row:
        rows.append(row)

    return InlineKeyboardMarkup(rows)


def _gender_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [
            [
                InlineKeyboardButton("ወንድ (Male)", callback_data="gender:ወንድ"),
                InlineKeyboardButton("ሴት (Female)", callback_data="gender:ሴት"),
            ]
        ]
    )


def _seat_keyboard(taken_seats: set[int]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    row: list[InlineKeyboardButton] = []

    for seat in range(1, TOTAL_SEATS + 1):
        label = f"{seat} ✓" if seat in taken_seats else str(seat)
        row.append(
            InlineKeyboardButton(
                label,
                callback_data=f"seat:{seat}" if seat not in taken_seats else "seat:taken",
            )
        )
        if len(row) == 7:
            rows.append(row)
            row = []

    if row:
        rows.append(row)

    rows.append([InlineKeyboardButton("Type seat number instead", callback_data="seat:manual")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    existing = find_registration_by_user(user.id)

    if existing:
        await update.message.reply_text(
            WELCOME_MESSAGE,
            parse_mode="HTML",
            disable_web_page_preview=True,
        )
        await update.message.reply_text(
            "You are already registered for this event.\n"
            f"Destination: {existing.get('destination', 'N/A')}\n"
            f"Seat: {existing['seat_number']}\n"
            f"Registration ID: <code>{existing['registration_id']}</code>\n"
            f"Payment: {_payment_status_label(existing.get('payment_status', 'pending'))}\n\n"
            "Use /pay to submit payment proof.\n"
            "Use /mycard after payment is verified.",
            parse_mode="HTML",
        )
        return

    keyboard = InlineKeyboardMarkup(
        [[InlineKeyboardButton("Register Now", callback_data="register:start")]]
    )
    await update.message.reply_text(
        WELCOME_MESSAGE,
        parse_mode="HTML",
        disable_web_page_preview=True,
    )
    await update.message.reply_text(
        "Tap the button below to register for the event.",
        reply_markup=keyboard,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (
        "<b>Available commands</b>\n"
        "/start - View event details\n"
        "/register - Start registration\n"
        "/pay - Submit payment proof\n"
        "/mystatus - Check registration and payment status\n"
        "/mycard - Get your registration card (after payment verified)\n"
        "/cancel - Cancel registration or payment in progress\n"
        "/help - Show this help message"
    )
    if is_admin(update.effective_user.id):
        text += (
            "\n\n<b>Admin commands</b>\n"
            "/pending - List payments awaiting verification\n"
            "/verify &lt;registration_id&gt; - Approve a payment\n"
            "/reject &lt;registration_id&gt; [reason] - Reject a payment"
        )
    await update.message.reply_text(text, parse_mode="HTML")


async def my_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    registration = find_registration_by_user(update.effective_user.id)
    if not registration:
        await update.message.reply_text("You are not registered yet. Use /register to sign up.")
        return

    message = (
        "<b>Registration status</b>\n\n"
        f"Destination: {registration.get('destination', 'N/A')}\n"
        f"Name: {registration['full_name']}\n"
        f"Seat: {registration['seat_number']}\n"
        f"ID: <code>{registration['registration_id']}</code>\n"
        f"Payment: {_payment_status_label(registration.get('payment_status', 'pending'))}\n"
    )
    status = registration.get("payment_status", "pending")
    if status == "pending":
        message += "\nUse /pay to submit your payment proof."
    elif status == "submitted":
        message += "\nYour payment is awaiting admin verification."
    elif status == "rejected":
        reason = registration.get("payment_rejection_reason") or "No reason provided."
        message += f"\nReason: {reason}\nPlease submit again with /pay."
    elif status == "verified":
        message += "\nUse /mycard to get your registration card."

    await update.message.reply_text(message, parse_mode="HTML")


async def my_card(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    registration = find_registration_by_user(user.id)

    if not registration:
        await update.message.reply_text(
            "You are not registered yet. Use /register to sign up."
        )
        return

    status = registration.get("payment_status", "pending")
    if status != "verified":
        await update.message.reply_text(
            f"Your payment is not verified yet.\n"
            f"Status: {_payment_status_label(status)}\n\n"
            "Submit payment with /pay or check /mystatus."
        )
        return

    await _send_registration_card(context, update.effective_chat.id, registration)


async def pay_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    registration = find_registration_by_user(update.effective_user.id)
    if not registration:
        await update.message.reply_text("You must register first. Use /register.")
        return ConversationHandler.END

    status = registration.get("payment_status", "pending")
    if status == "verified":
        await update.message.reply_text("Your payment is already verified. Use /mycard for your registration card.")
        return ConversationHandler.END
    if status == "submitted":
        await update.message.reply_text(
            "Your payment proof is already submitted and awaiting admin verification.\n"
            "Check /mystatus for updates."
        )
        return ConversationHandler.END

    await update.message.reply_text(
        PAYMENT_INSTRUCTIONS + "\n\n"
        "<b>Submit payment proof</b>\n"
        "Send a screenshot, receipt, payment link, or transaction reference.\n\n"
        "Use /cancel to stop.",
        parse_mode="HTML",
    )
    return PAYMENT_PROOF


async def receive_payment_proof(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user
    registration = find_registration_by_user(user.id)
    if not registration:
        await update.message.reply_text("Registration not found. Use /register first.")
        return ConversationHandler.END

    message = update.message
    proof_text = ""
    file_id = ""
    file_type = ""

    if message.photo:
        file_id = message.photo[-1].file_id
        file_type = "photo"
        proof_text = message.caption or "Payment screenshot"
    elif message.document:
        file_id = message.document.file_id
        file_type = "document"
        proof_text = message.caption or message.document.file_name or "Payment receipt"
    elif message.text:
        try:
            proof_text = validate_payment_proof(message.text)
        except ValidationError as error:
            await message.reply_text(
                f"❌ {error.message}\n\nPlease send a valid payment proof or /cancel."
            )
            return PAYMENT_PROOF
    else:
        await message.reply_text(
            "Please send a photo, document, or text with your payment link/reference.\n"
            "Use /cancel to stop."
        )
        return PAYMENT_PROOF

    try:
        updated = submit_payment(
            registration["registration_id"],
            proof_text=proof_text,
            file_id=file_id,
            file_type=file_type,
        )
    except ValueError as error:
        await message.reply_text(f"❌ {error}")
        return ConversationHandler.END

    await message.reply_text(
        "<b>Payment proof submitted!</b> ✅\n\n"
        "An admin will review your payment shortly.\n"
        "You will receive your registration card once approved.\n\n"
        "Check status anytime with /mystatus.",
        parse_mode="HTML",
    )
    await _notify_admins_of_payment(context, updated)
    return ConversationHandler.END


async def admin_pending(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("You are not authorized to use this command.")
        return

    pending = list_pending_payments()
    if not pending:
        await update.message.reply_text("No payments awaiting verification.")
        return

    await update.message.reply_text(f"<b>{len(pending)} payment(s) pending review</b>", parse_mode="HTML")
    for registration in pending:
        summary = (
            f"Destination: {registration.get('destination', 'N/A')}\n"
            f"Name: {registration['full_name']}\n"
            f"Phone: {registration['phone']}\n"
            f"Seat: {registration['seat_number']}\n"
            f"ID: <code>{registration['registration_id']}</code>"
        )
        if registration.get("payment_proof_text"):
            summary += f"\nReference: {registration['payment_proof_text']}"

        await update.message.reply_text(
            summary,
            parse_mode="HTML",
            reply_markup=_admin_review_keyboard(registration["registration_id"]),
        )

        file_id = registration.get("payment_proof_file_id")
        file_type = registration.get("payment_proof_file_type")
        if file_id and file_type == "photo":
            await update.message.reply_photo(photo=file_id)
        elif file_id and file_type == "document":
            await update.message.reply_document(document=file_id)


async def admin_verify_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("You are not authorized to use this command.")
        return

    if not context.args:
        await update.message.reply_text("Usage: /verify <registration_id>")
        return

    await _process_payment_approval(update, context, context.args[0])


async def admin_reject_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_admin(update.effective_user.id):
        await update.message.reply_text("You are not authorized to use this command.")
        return

    if not context.args:
        await update.message.reply_text("Usage: /reject <registration_id> [reason]")
        return

    registration_id = context.args[0]
    reason = " ".join(context.args[1:]) if len(context.args) > 1 else ""
    await _process_payment_rejection(update, context, registration_id, reason)


async def _process_payment_approval(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    registration_id: str,
) -> None:
    admin_id = update.effective_user.id
    try:
        registration = verify_payment(registration_id, admin_id)
    except ValueError as error:
        target = update.callback_query.message if update.callback_query else update.message
        await target.reply_text(f"❌ {error}")
        return

    user_id = registration["telegram_user_id"]
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=(
                "<b>Payment verified!</b> ✅\n\n"
                "Your payment has been approved. Here is your registration card:"
            ),
            parse_mode="HTML",
        )
        await _send_registration_card(context, user_id, registration)
    except Exception:
        logger.exception("Failed to notify user %s about payment approval", user_id)

    confirmation = (
        f"Payment approved for {registration['full_name']} "
        f"(seat {registration['seat_number']})."
    )
    if update.callback_query:
        await update.callback_query.answer("Payment approved")
        await update.callback_query.message.reply_text(confirmation)
    else:
        await update.message.reply_text(confirmation)


async def _process_payment_rejection(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    registration_id: str,
    reason: str,
) -> None:
    admin_id = update.effective_user.id
    try:
        registration = reject_payment(registration_id, admin_id, reason)
    except ValueError as error:
        target = update.callback_query.message if update.callback_query else update.message
        await target.reply_text(f"❌ {error}")
        return

    user_id = registration["telegram_user_id"]
    rejection_message = (
        "<b>Payment rejected</b> ❌\n\n"
        f"Reason: {reason or 'No reason provided.'}\n\n"
        "Please submit your payment proof again with /pay."
    )
    try:
        await context.bot.send_message(
            chat_id=user_id,
            text=rejection_message,
            parse_mode="HTML",
        )
    except Exception:
        logger.exception("Failed to notify user %s about payment rejection", user_id)

    confirmation = f"Payment rejected for {registration['full_name']}."
    if update.callback_query:
        await update.callback_query.answer("Payment rejected")
        await update.callback_query.message.reply_text(confirmation)
    else:
        await update.message.reply_text(confirmation)


async def admin_payment_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    if not is_admin(query.from_user.id):
        await query.answer("Not authorized", show_alert=True)
        return

    _, action, registration_id = query.data.split(":", 2)
    if action == "approve":
        await _process_payment_approval(update, context, registration_id)
    elif action == "reject":
        await _process_payment_rejection(
            update,
            context,
            registration_id,
            "Payment could not be verified. Please resubmit with /pay.",
        )


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    context.user_data.pop(_registration_key(user_id), None)

    message = update.message or (update.callback_query.message if update.callback_query else None)
    if message:
        await message.reply_text("Cancelled. Use /register or /pay to continue.")
    return ConversationHandler.END


async def register_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user = update.effective_user

    if find_registration_by_user(user.id):
        target = update.message or update.callback_query.message
        await target.reply_text(
            "You are already registered.\n"
            "Use /pay to submit payment or /mystatus to check your status."
        )
        return ConversationHandler.END

    context.user_data[_registration_key(user.id)] = {}

    registration_intro = (
        "<b>Registration</b>\n\n"
        f"Step 1/{TOTAL_STEPS}\n"
        "Select your destination *\n\n"
        "Where would you like to go?"
    )

    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.message.reply_text(
            registration_intro,
            parse_mode="HTML",
            reply_markup=_destination_keyboard(),
        )
    else:
        await update.message.reply_text(
            registration_intro,
            parse_mode="HTML",
            reply_markup=_destination_keyboard(),
        )

    return DESTINATION


async def receive_destination_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    _, value = query.data.split(":", 1)
    try:
        draft["destination"] = validate_destination(value)
    except ValidationError as error:
        await query.message.reply_text(
            f"❌ {error.message}",
            reply_markup=_destination_keyboard(),
        )
        return DESTINATION

    await query.message.reply_text(
        f"Step 2/{TOTAL_STEPS}\n"
        f"Destination: <b>{draft['destination']}</b>\n\n"
        "ሙሉ ስም (Full Name) *\n\n"
        "Please type your full name.",
        parse_mode="HTML",
    )
    return FULL_NAME


async def receive_full_name(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    try:
        draft["full_name"] = validate_full_name(update.message.text or "")
    except ValidationError as error:
        await update.message.reply_text(
            f"❌ {error.message}\n\nPlease enter your full name again."
        )
        return FULL_NAME

    await update.message.reply_text(
        f"Step 3/{TOTAL_STEPS}\n"
        "ፆታ (Gender) *\n\n"
        "Please choose your gender:",
        reply_markup=_gender_keyboard(),
    )
    return GENDER


async def receive_gender_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    try:
        draft["gender"] = validate_gender(update.message.text or "")
    except ValidationError as error:
        await update.message.reply_text(
            f"❌ {error.message}",
            reply_markup=_gender_keyboard(),
        )
        return GENDER

    await update.message.reply_text(
        f"Step 4/{TOTAL_STEPS}\n"
        "ስልክ ቁጥር (Phone Number) *\n\n"
        "Please type your phone number.\n"
        "Example: 0912345678 or +251912345678"
    )
    return PHONE


async def receive_gender_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    _, value = query.data.split(":", 1)
    try:
        draft["gender"] = validate_gender(value)
    except ValidationError as error:
        await query.message.reply_text(
            f"❌ {error.message}",
            reply_markup=_gender_keyboard(),
        )
        return GENDER

    await query.message.reply_text(
        f"Step 4/{TOTAL_STEPS}\n"
        "ስልክ ቁጥር (Phone Number) *\n\n"
        "Please type your phone number.\n"
        "Example: 0912345678 or +251912345678"
    )
    return PHONE


async def receive_phone(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    try:
        draft["phone"] = validate_phone(update.message.text or "")
    except ValidationError as error:
        await update.message.reply_text(
            f"❌ {error.message}\n\nPlease enter your phone number again."
        )
        return PHONE

    await update.message.reply_text(
        f"Step 5/{TOTAL_STEPS}\n"
        "አድራሻ (Address) *\n\n"
        "Please type your address."
    )
    return ADDRESS


async def receive_address(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    user_id = update.effective_user.id
    draft = context.user_data.setdefault(_registration_key(user_id), {})

    try:
        draft["address"] = validate_address(update.message.text or "")
    except ValidationError as error:
        await update.message.reply_text(
            f"❌ {error.message}\n\nPlease enter your address again."
        )
        return ADDRESS

    destination = draft.get("destination", DESTINATIONS[0])
    taken_seats = get_taken_seats(destination)
    await update.message.reply_text(
        f"Step 6/{TOTAL_STEPS}\n"
        f"Destination: <b>{destination}</b>\n"
        "Book Your Seat Number *\n\n"
        f"Choose an available seat (1–{TOTAL_SEATS}):",
        parse_mode="HTML",
        reply_markup=_seat_keyboard(taken_seats),
    )
    return SEAT


async def receive_seat_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()

    user_id = update.effective_user.id
    draft = context.user_data.get(_registration_key(user_id), {})
    destination = draft.get("destination", DESTINATIONS[0])
    _, value = query.data.split(":", 1)

    if value == "taken":
        await query.message.reply_text(
            "That seat is already taken. Please choose another one.",
            reply_markup=_seat_keyboard(get_taken_seats(destination)),
        )
        return SEAT

    if value == "manual":
        await query.message.reply_text(
            f"Please type your preferred seat number (1–{TOTAL_SEATS})."
        )
        return SEAT

    return await _finalize_registration(update, context, value)


async def receive_seat_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _finalize_registration(update, context, update.message.text or "")


async def _finalize_registration(
    update: Update,
    context: ContextTypes.DEFAULT_TYPE,
    seat_value: str,
) -> int:
    user = update.effective_user
    user_id = user.id
    draft = context.user_data.get(_registration_key(user_id), {})
    destination = draft.get("destination", DESTINATIONS[0])
    taken_seats = get_taken_seats(destination)
    reply_target = update.message or update.callback_query.message

    required_fields = ("destination", "full_name", "gender", "phone", "address")
    if not all(draft.get(field) for field in required_fields):
        await reply_target.reply_text(
            "Registration data is incomplete. Please start again with /register."
        )
        context.user_data.pop(_registration_key(user_id), None)
        return ConversationHandler.END

    try:
        seat_number = validate_seat_number(seat_value, taken_seats, destination)
    except ValidationError as error:
        await reply_target.reply_text(
            f"❌ {error.message}\n\nPlease choose another seat.",
            reply_markup=_seat_keyboard(get_taken_seats(destination)),
        )
        return SEAT

    try:
        registration = save_registration(
            full_name=draft["full_name"],
            gender=draft["gender"],
            phone=draft["phone"],
            address=draft["address"],
            destination=destination,
            seat_number=seat_number,
            telegram_user_id=user_id,
            telegram_username=user.username,
        )

    except ValueError as error:
        await reply_target.reply_text(
            f"❌ {error}\n\nPlease choose another seat.",
            reply_markup=_seat_keyboard(get_taken_seats(destination)),
        )
        return SEAT
    except Exception:
        logger.exception("Failed to save registration for user %s", user_id)
        await reply_target.reply_text(
            "Something went wrong while saving your registration. "
            "Please try again with /register."
        )
        context.user_data.pop(_registration_key(user_id), None)
        return ConversationHandler.END

    context.user_data.pop(_registration_key(user_id), None)

    summary = (
        "<b>Registration complete!</b> ✅\n\n"
        f"Destination: {registration['destination']}\n"
        f"Name: {registration['full_name']}\n"
        f"Gender: {registration['gender']}\n"
        f"Phone: {registration['phone']}\n"
        f"Address: {registration['address']}\n"
        f"Seat: {registration['seat_number']}\n"
        f"Registration ID: <code>{registration['registration_id']}</code>\n\n"
        "Next step: complete your payment and submit proof with /pay.\n"
        "Your registration card will be sent after an admin verifies your payment."
    )

    await reply_target.reply_text(summary, parse_mode="HTML")
    await reply_target.reply_text(PAYMENT_INSTRUCTIONS, parse_mode="HTML")
    await reply_target.reply_text(
        ANNOUNCEMENT_MESSAGE,
        parse_mode="HTML",
        disable_web_page_preview=True,
        reply_markup=_announcement_keyboard(),
    )

    return ConversationHandler.END


def build_application() -> Application:
    if not TELEGRAM_BOT_TOKEN:
        raise RuntimeError(
            "TELEGRAM_BOT_TOKEN is not set.\n"
            "Create a .env file in the project folder (copy from .env.example) and add your bot token from @BotFather."
        )

    application = Application.builder().token(TELEGRAM_BOT_TOKEN).build()

    registration_handler = ConversationHandler(
        entry_points=[
            CommandHandler("register", register_start),
            CallbackQueryHandler(register_start, pattern=r"^register:start$"),
        ],
        states={
            DESTINATION: [
                CallbackQueryHandler(receive_destination_callback, pattern=r"^destination:")
            ],
            FULL_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_full_name)],
            GENDER: [
                CallbackQueryHandler(receive_gender_callback, pattern=r"^gender:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_gender_text),
            ],
            PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_phone)],
            ADDRESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, receive_address)],
            SEAT: [
                CallbackQueryHandler(receive_seat_callback, pattern=r"^seat:"),
                MessageHandler(filters.TEXT & ~filters.COMMAND, receive_seat_text),
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    payment_handler = ConversationHandler(
        entry_points=[CommandHandler("pay", pay_start)],
        states={
            PAYMENT_PROOF: [
                MessageHandler(
                    filters.PHOTO | filters.Document.ALL | (filters.TEXT & ~filters.COMMAND),
                    receive_payment_proof,
                )
            ],
        },
        fallbacks=[CommandHandler("cancel", cancel)],
        allow_reentry=True,
    )

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("mystatus", my_status))
    application.add_handler(CommandHandler("mycard", my_card))
    application.add_handler(CommandHandler("pending", admin_pending))
    application.add_handler(CommandHandler("verify", admin_verify_command))
    application.add_handler(CommandHandler("reject", admin_reject_command))
    application.add_handler(CallbackQueryHandler(admin_payment_callback, pattern=r"^pay:"))
    application.add_handler(payment_handler)
    application.add_handler(registration_handler)

    if not ADMIN_TELEGRAM_IDS:
        logger.warning(
            "ADMIN_TELEGRAM_IDS is empty. Add admin user IDs to .env so payments can be verified."
        )

    return application


def main() -> None:
    for warning in deployment_warnings():
        logger.warning("Deploy check: %s", warning)

    application = build_application()
    logger.info("Bot started")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
