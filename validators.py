import re

from config import DESTINATIONS, MAX_ADDRESS_LENGTH, MAX_NAME_LENGTH, MIN_NAME_LENGTH, TOTAL_SEATS

ETHIOPIAN_PHONE_PATTERN = re.compile(
    r"^(?:\+251|251|0)?(9\d{8}|7\d{8})$"
)


class ValidationError(Exception):
    def __init__(self, message: str):
        self.message = message
        super().__init__(message)


def validate_full_name(value: str) -> str:
    name = " ".join(value.strip().split())
    if len(name) < MIN_NAME_LENGTH:
        raise ValidationError(
            f"Please enter your full name (at least {MIN_NAME_LENGTH} characters)."
        )
    if len(name) > MAX_NAME_LENGTH:
        raise ValidationError(
            f"Name is too long. Please use {MAX_NAME_LENGTH} characters or fewer."
        )
    if not re.search(r"[\w\u1200-\u137F]", name, re.UNICODE):
        raise ValidationError("Please enter a valid full name.")
    return name


def validate_gender(value: str) -> str:
    normalized = value.strip().lower()
    mapping = {
        "male": "ወንድ",
        "female": "ሴት",
        "ወንድ": "ወንድ",
        "ሴት": "ሴት",
        "m": "ወንድ",
        "f": "ሴት",
    }
    if normalized not in mapping:
        raise ValidationError("Please choose a valid gender: ወንድ (Male) or ሴት (Female).")
    return mapping[normalized]


def validate_phone(value: str) -> str:
    cleaned = re.sub(r"[\s\-()]", "", value.strip())
    if not cleaned:
        raise ValidationError("Phone number is required.")

    if not ETHIOPIAN_PHONE_PATTERN.match(cleaned):
        raise ValidationError(
            "Please enter a valid Ethiopian phone number.\n"
            "Examples: 0912345678, +251912345678, 251912345678"
        )

    digits = re.sub(r"\D", "", cleaned)
    if digits.startswith("251"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]

    return f"+251{digits}"


def validate_address(value: str) -> str:
    address = " ".join(value.strip().split())
    if len(address) < 3:
        raise ValidationError("Please enter a valid address (at least 3 characters).")
    if len(address) > MAX_ADDRESS_LENGTH:
        raise ValidationError(
            f"Address is too long. Please use {MAX_ADDRESS_LENGTH} characters or fewer."
        )
    return address


def validate_destination(value: str) -> str:
    cleaned = value.strip()
    if cleaned not in DESTINATIONS:
        raise ValidationError(
            "Please choose a valid destination from the menu."
        )
    return cleaned


def validate_seat_number(value: str, taken_seats: set[int], destination: str = "") -> int:
    cleaned = value.strip()
    if not cleaned.isdigit():
        raise ValidationError("Seat number must be a number between 1 and 21.")

    seat = int(cleaned)
    if seat < 1 or seat > TOTAL_SEATS:
        raise ValidationError(f"Please choose a seat number from 1 to {TOTAL_SEATS}.")

    if seat in taken_seats:
        suffix = f" for {destination}" if destination else ""
        raise ValidationError(
            f"Seat {seat} is already taken{suffix}. Please choose another seat."
        )

    return seat


def validate_payment_proof(value: str) -> str:
    proof = " ".join(value.strip().split())
    if len(proof) < 4:
        raise ValidationError(
            "Please send a payment link, transaction reference, or screenshot."
        )
    if len(proof) > 500:
        raise ValidationError("Payment reference is too long (max 500 characters).")
    return proof
