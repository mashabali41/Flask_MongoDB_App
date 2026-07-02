import os
from datetime import datetime

from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash

from database import get_db


def ensure_indexes() -> None:
    db = get_db()
    db.admins.create_index("email", unique=True)
    db.residents.create_index("house_number", unique=True)
    db.residents.create_index("email", unique=True)
    db.bills.create_index("house_number")
    db.bills.create_index("status")
    db.bills.create_index("created_at")
    db.announcements.create_index("created_at")
    db.complaints.create_index("house_number")


def ensure_admin_user() -> bool:
    """
    Ensure the configured admin exists with password from .env.
    Uses upsert so it survives DB drops and Flask debug double-start races.
    Returns True if an admin account is present after this call.
    """
    db = get_db()
    email = os.getenv("ADMIN_EMAIL", "admin@admin.com").strip().lower()
    password = os.getenv("ADMIN_PASSWORD", "admin")
    name = os.getenv("ADMIN_NAME", "Society Administrator")
    now = datetime.utcnow()

    try:
        db.admins.update_one(
            {"email": email},
            {
                "$set": {
                    "email": email,
                    "name": name,
                    "role": "admin",
                    "password": generate_password_hash(password),
                },
                "$setOnInsert": {"created_at": now},
            },
            upsert=True,
        )
    except DuplicateKeyError:
        # Rare race: another worker inserted the same email milliseconds ago
        pass

    if db.admins.find_one({"email": email}):
        return True

    # Fallback: any admin document (e.g. different email in DB)
    return db.admins.count_documents({}) > 0


def seed_public_content() -> None:
    db = get_db()
    if db.announcements.count_documents({}) > 0:
        return

    society = os.getenv("SOCIETY_NAME", "Green Valley Housing Society")
    db.settings.replace_one(
        {"key": "society"},
        {
            "key": "society",
            "name": society,
            "address": os.getenv(
                "SOCIETY_ADDRESS", "123 Community Lane, City"
            ),
            "contact_email": os.getenv("SOCIETY_EMAIL", "office@society.local"),
            "contact_phone": os.getenv("SOCIETY_PHONE", "+1 234 567 8900"),
            "about": (
                "A resident-focused society utilities platform for electricity, "
                "water, gas, maintenance, and sewerage billing — organized by house number."
            ),
        },
        upsert=True,
    )

    db.announcements.insert_one(
        {
            "title": "Welcome to the Society Portal",
            "body": "Residents can sign in to view and pay bills for their house. "
            "Contact the management office for any billing queries.",
            "is_published": True,
            "created_at": datetime.utcnow(),
        }
    )
