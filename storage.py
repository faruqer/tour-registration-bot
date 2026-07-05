import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import DATA_DIR, DESTINATIONS, REGISTRATIONS_FILE

_lock = threading.Lock()


def _ensure_data_dir() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)


def _empty_store() -> dict[str, Any]:
    return {"registrations": {}, "taken_seats": {}}


def _normalize_taken_seats(data: dict[str, Any]) -> dict[str, list[int]]:
    taken = data.get("taken_seats", {})
    if isinstance(taken, list):
        legacy = sorted({int(seat) for seat in taken})
        data["taken_seats"] = {DESTINATIONS[0]: legacy} if legacy else {}
        return data["taken_seats"]
    if not isinstance(taken, dict):
        data["taken_seats"] = {}
        return data["taken_seats"]

    normalized: dict[str, list[int]] = {}
    for destination, seats in taken.items():
        normalized[destination] = sorted({int(seat) for seat in seats})
    data["taken_seats"] = normalized
    return normalized


def _normalize_registration(record: dict[str, Any]) -> dict[str, Any]:
    if "card_path" not in record and record.get("qr_code_path"):
        record["card_path"] = record["qr_code_path"].replace("qrcodes", "cards")
    record.setdefault("card_path", "")
    record.setdefault("destination", DESTINATIONS[0])
    record.setdefault("payment_status", "verified")
    record.setdefault("payment_proof_text", "")
    record.setdefault("payment_proof_file_id", "")
    record.setdefault("payment_proof_file_type", "")
    record.setdefault("payment_submitted_at", "")
    record.setdefault("payment_verified_at", "")
    record.setdefault("payment_verified_by", None)
    record.setdefault("payment_rejection_reason", "")
    return record


def _load_raw() -> dict[str, Any]:
    _ensure_data_dir()
    if not REGISTRATIONS_FILE.exists():
        return _empty_store()

    try:
        with REGISTRATIONS_FILE.open("r", encoding="utf-8") as file:
            data = json.load(file)
    except (json.JSONDecodeError, OSError):
        backup = REGISTRATIONS_FILE.with_suffix(".corrupt.json")
        try:
            REGISTRATIONS_FILE.rename(backup)
        except OSError:
            pass
        return _empty_store()

    if not isinstance(data, dict):
        return _empty_store()

    data.setdefault("registrations", {})
    data.setdefault("taken_seats", {})
    _normalize_taken_seats(data)

    for registration_id, record in data["registrations"].items():
        record["registration_id"] = registration_id
        _normalize_registration(record)

    return data


def _save_raw(data: dict[str, Any]) -> None:
    _ensure_data_dir()
    temp_path = REGISTRATIONS_FILE.with_suffix(".tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)
    temp_path.replace(REGISTRATIONS_FILE)


def get_taken_seats(destination: str) -> set[int]:
    with _lock:
        data = _load_raw()
        taken = _normalize_taken_seats(data)
        return {int(seat) for seat in taken.get(destination, [])}


def find_registration_by_user(telegram_user_id: int) -> dict[str, Any] | None:
    with _lock:
        data = _load_raw()
        for registration in data["registrations"].values():
            if registration.get("telegram_user_id") == telegram_user_id:
                return _normalize_registration(registration.copy())
    return None


def find_registration_by_id(registration_id: str) -> dict[str, Any] | None:
    with _lock:
        data = _load_raw()
        record = data["registrations"].get(registration_id)
        if record is None:
            return None
        return _normalize_registration(record.copy())


def update_card_path(registration_id: str, card_path: str) -> None:
    with _lock:
        data = _load_raw()
        if registration_id not in data["registrations"]:
            raise ValueError("Registration not found.")
        data["registrations"][registration_id]["card_path"] = card_path
        _save_raw(data)


def save_registration(
    *,
    full_name: str,
    gender: str,
    phone: str,
    address: str,
    destination: str,
    seat_number: int,
    telegram_user_id: int,
    telegram_username: str | None,
) -> dict[str, Any]:
    with _lock:
        data = _load_raw()
        taken_seats = _normalize_taken_seats(data)
        destination_seats = {int(seat) for seat in taken_seats.get(destination, [])}

        for registration in data["registrations"].values():
            if registration.get("telegram_user_id") == telegram_user_id:
                raise ValueError("You are already registered for this event.")

        if seat_number in destination_seats:
            raise ValueError(f"Seat {seat_number} is no longer available for {destination}.")

        registration_id = str(uuid.uuid4())
        record = {
            "registration_id": registration_id,
            "full_name": full_name,
            "gender": gender,
            "phone": phone,
            "address": address,
            "destination": destination,
            "seat_number": seat_number,
            "telegram_user_id": telegram_user_id,
            "telegram_username": telegram_username or "",
            "registered_at": datetime.now(timezone.utc).isoformat(),
            "card_path": "",
            "payment_status": "pending",
            "payment_proof_text": "",
            "payment_proof_file_id": "",
            "payment_proof_file_type": "",
            "payment_submitted_at": "",
            "payment_verified_at": "",
            "payment_verified_by": None,
            "payment_rejection_reason": "",
        }

        data["registrations"][registration_id] = record
        if seat_number not in destination_seats:
            taken_seats.setdefault(destination, [])
            taken_seats[destination] = sorted(destination_seats | {seat_number})
            data["taken_seats"] = taken_seats

        _save_raw(data)
        return record.copy()


def submit_payment(
    registration_id: str,
    *,
    proof_text: str = "",
    file_id: str = "",
    file_type: str = "",
) -> dict[str, Any]:
    with _lock:
        data = _load_raw()
        record = data["registrations"].get(registration_id)
        if record is None:
            raise ValueError("Registration not found.")

        status = record.get("payment_status", "pending")
        if status == "verified":
            raise ValueError("Payment is already verified.")
        if status == "submitted":
            raise ValueError("Payment proof is already submitted and awaiting review.")

        if not proof_text and not file_id:
            raise ValueError("Payment proof is required.")

        record["payment_status"] = "submitted"
        record["payment_proof_text"] = proof_text
        record["payment_proof_file_id"] = file_id
        record["payment_proof_file_type"] = file_type
        record["payment_submitted_at"] = datetime.now(timezone.utc).isoformat()
        record["payment_rejection_reason"] = ""

        _save_raw(data)
        return _normalize_registration(record.copy())


def verify_payment(registration_id: str, admin_user_id: int) -> dict[str, Any]:
    with _lock:
        data = _load_raw()
        record = data["registrations"].get(registration_id)
        if record is None:
            raise ValueError("Registration not found.")

        if record.get("payment_status") == "verified":
            raise ValueError("Payment is already verified.")

        record["payment_status"] = "verified"
        record["payment_verified_at"] = datetime.now(timezone.utc).isoformat()
        record["payment_verified_by"] = admin_user_id
        record["payment_rejection_reason"] = ""

        _save_raw(data)
        return _normalize_registration(record.copy())


def reject_payment(
    registration_id: str,
    admin_user_id: int,
    reason: str = "",
) -> dict[str, Any]:
    with _lock:
        data = _load_raw()
        record = data["registrations"].get(registration_id)
        if record is None:
            raise ValueError("Registration not found.")

        if record.get("payment_status") == "verified":
            raise ValueError("Cannot reject an already verified payment.")

        record["payment_status"] = "rejected"
        record["payment_verified_by"] = admin_user_id
        record["payment_rejection_reason"] = reason.strip()
        record["payment_verified_at"] = datetime.now(timezone.utc).isoformat()

        _save_raw(data)
        return _normalize_registration(record.copy())


def list_registrations() -> list[dict[str, Any]]:
    with _lock:
        data = _load_raw()
        return [_normalize_registration(record.copy()) for record in data["registrations"].values()]


def list_pending_payments() -> list[dict[str, Any]]:
    return [
        registration
        for registration in list_registrations()
        if registration.get("payment_status") == "submitted"
    ]
