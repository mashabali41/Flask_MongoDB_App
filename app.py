import os
from datetime import datetime, timedelta
from functools import wraps

import jwt
from bson import ObjectId
from bson.errors import InvalidId
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS
from werkzeug.security import check_password_hash, generate_password_hash

from bootstrap import ensure_admin_user, ensure_indexes, seed_public_content
from database import get_db
from serializers import (
    serialize_admin,
    serialize_announcement,
    serialize_bill,
    serialize_complaint,
    serialize_resident,
)
from validators import (
    BILL_STATUSES,
    UTILITY_TYPES,
    normalize_house,
    validate_email,
    validate_house_number,
    validate_name,
    validate_password,
    validate_phone,
)

load_dotenv()

app = Flask(__name__, static_folder="static", static_url_path="/static")
CORS(app, supports_credentials=True)

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY:
    raise RuntimeError("SECRET_KEY must be set in environment (.env)")

JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "24"))
FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")


# ─── Auth helpers ─────────────────────────────────────────────────────────────

def create_token(account_type: str, doc: dict) -> str:
    payload = {
        "sub": str(doc["_id"]),
        "type": account_type,
        "email": doc.get("email"),
        "name": doc.get("name"),
        "exp": datetime.utcnow() + timedelta(hours=JWT_EXPIRY_HOURS),
    }
    if account_type == "resident":
        payload["houseNumber"] = doc.get("house_number")
    return jwt.encode(payload, SECRET_KEY, algorithm="HS256")


def decode_token():
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None, None
    try:
        payload = jwt.decode(auth[7:], SECRET_KEY, algorithms=["HS256"])
    except jwt.PyJWTError:
        return None, None
    return payload, payload.get("type")


def get_admin():
    payload, typ = decode_token()
    if typ != "admin" or not payload:
        return None
    try:
        return get_db().admins.find_one({"_id": ObjectId(payload["sub"])})
    except InvalidId:
        return None


def get_resident():
    payload, typ = decode_token()
    if typ != "resident" or not payload:
        return None
    try:
        return get_db().residents.find_one({"_id": ObjectId(payload["sub"])})
    except InvalidId:
        return None


def require_admin(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        admin = get_admin()
        if not admin:
            return jsonify({"error": "Unauthorized"}), 401
        return f(admin, *args, **kwargs)

    return wrapped


def require_resident(f):
    @wraps(f)
    def wrapped(*args, **kwargs):
        resident = get_resident()
        if not resident:
            return jsonify({"error": "Unauthorized"}), 401
        return f(resident, *args, **kwargs)

    return wrapped


def parse_object_id(value: str):
    try:
        return ObjectId(value)
    except InvalidId:
        return None


def find_resident_by_house(house: str):
    return get_db().residents.find_one(
        {"house_number": normalize_house(house), "status": {"$ne": "removed"}}
    )


# ─── Static pages ─────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return send_from_directory("static", "index.html")


@app.route("/<path:path>")
def static_files(path):
    full = os.path.join("static", path)
    if os.path.isfile(full):
        return send_from_directory("static", path)
    return send_from_directory("static", "index.html")


# ─── Public API (no auth) ────────────────────────────────────────────────────

@app.get("/api/public/society")
def public_society():
    settings = get_db().settings.find_one({"key": "society"}) or {}
    settings.pop("_id", None)
    settings.pop("key", None)
    return jsonify({"society": settings})


@app.get("/api/public/announcements")
def public_announcements():
    items = (
        get_db()
        .announcements.find({"is_published": True})
        .sort("created_at", -1)
        .limit(10)
    )
    return jsonify({"announcements": [serialize_announcement(a) for a in items]})


@app.get("/api/health")
def health():
    try:
        get_db().command("ping")
        return jsonify({"status": "ok", "database": "connected"})
    except Exception as exc:
        return jsonify({"status": "error", "database": str(exc)}), 503


# ─── Admin auth ────────────────────────────────────────────────────────────────

@app.get("/api/setup/status")
def setup_status():
    """Check whether admin exists (helpful after dropping the database)."""
    try:
        db = get_db()
        db.command("ping")
        count = db.admins.count_documents({})
        email = os.getenv("ADMIN_EMAIL", "admin@admin.com").strip().lower()
        configured = db.admins.find_one({"email": email}) is not None
        return jsonify(
            {
                "database": "connected",
                "adminCount": count,
                "configuredAdminExists": configured,
                "configuredAdminEmail": email,
                "manageLoginUrl": "/static/manage/login.html",
                "hint": (
                    "Use the management login URL (not the resident portal). "
                    "After dropping the DB, restart the server or run: python reset_admin.py"
                )
                if count == 0
                else None,
            }
        )
    except Exception as exc:
        return jsonify({"database": "error", "message": str(exc)}), 503


@app.post("/api/admin/auth/login")
def admin_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    db = get_db()
    if db.admins.count_documents({}) == 0:
        ensure_admin_user()

    admin = db.admins.find_one({"email": email})
    if not admin or not check_password_hash(admin["password"], password):
        return jsonify(
            {
                "error": "Invalid credentials. Management login uses admin@admin.com "
                "(see ADMIN_EMAIL in .env) — not the resident portal."
            }
        ), 401

    return jsonify(
        {
            "token": create_token("admin", admin),
            "user": serialize_admin(admin),
        }
    )


@app.get("/api/admin/auth/me")
@require_admin
def admin_me(admin):
    return jsonify({"user": serialize_admin(admin)})


# ─── Resident auth (portal) ──────────────────────────────────────────────────

@app.post("/api/portal/auth/login")
def resident_login():
    data = request.get_json(silent=True) or {}
    email = (data.get("email") or "").strip().lower()
    password = data.get("password") or ""
    if not email or not password:
        return jsonify({"error": "Email and password are required"}), 400

    resident = get_db().residents.find_one(
        {"email": email, "status": "active", "account_active": True}
    )
    if not resident or not resident.get("password"):
        return jsonify({"error": "Invalid credentials or account not activated"}), 401
    if not check_password_hash(resident["password"], password):
        return jsonify({"error": "Invalid credentials"}), 401

    return jsonify(
        {
            "token": create_token("resident", resident),
            "user": serialize_resident(resident),
        }
    )


@app.post("/api/portal/auth/activate")
def resident_activate():
    """Resident sets password after admin has registered their house."""
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    house = normalize_house(data.get("houseNumber") or "")
    password = data.get("password") or ""

    for err in (
        validate_name(name),
        validate_email(email),
        validate_house_number(house),
        validate_password(password),
    ):
        if err:
            return jsonify({"error": err}), 400

    db = get_db()
    resident = db.residents.find_one(
        {"house_number": house, "status": "active", "account_active": False}
    )
    if not resident:
        return jsonify(
            {"error": "No pending registration for this house number. Contact society office."}
        ), 404
    if resident["email"].lower() != email:
        return jsonify({"error": "Email does not match society records for this house"}), 400

    db.residents.update_one(
        {"_id": resident["_id"]},
        {
            "$set": {
                "name": name,
                "password": generate_password_hash(password),
                "account_active": True,
                "activated_at": datetime.utcnow(),
            }
        },
    )
    updated = db.residents.find_one({"_id": resident["_id"]})
    return jsonify(
        {
            "token": create_token("resident", updated),
            "user": serialize_resident(updated),
        }
    ), 201


@app.get("/api/portal/auth/me")
@require_resident
def resident_me(resident):
    return jsonify({"user": serialize_resident(resident)})


# ─── Admin: Residents (1–2, 5, 7) ────────────────────────────────────────────

@app.get("/api/admin/residents")
@require_admin
def list_residents(admin):
    q = request.args.get("q", "").strip()
    block = request.args.get("block", "").strip()
    filt = {"status": {"$ne": "removed"}}
    if block:
        filt["block"] = block
    cursor = get_db().residents.find(filt).sort("house_number", 1)
    residents = [serialize_resident(r) for r in cursor]
    if q:
        q_lower = q.lower()
        residents = [
            r
            for r in residents
            if q_lower in r.get("houseNumber", "").lower()
            or q_lower in r.get("name", "").lower()
            or q_lower in r.get("email", "").lower()
        ]
    return jsonify({"residents": residents, "total": len(residents)})


@app.get("/api/admin/residents/search")
@require_admin
def search_resident_by_house(admin):
    house = request.args.get("house", "").strip()
    if not house:
        return jsonify({"error": "House number query parameter is required"}), 400
    resident = find_resident_by_house(house)
    if not resident:
        return jsonify({"error": "No resident found for this house number"}), 404
    bills = list(
        get_db()
        .bills.find({"house_number": resident["house_number"]})
        .sort("created_at", -1)
        .limit(20)
    )
    return jsonify(
        {
            "resident": serialize_resident(resident),
            "recentBills": [serialize_bill(b) for b in bills],
        }
    )


@app.post("/api/admin/residents")
@require_admin
def add_resident(admin):
    data = request.get_json(silent=True) or {}
    name = (data.get("name") or "").strip()
    email = (data.get("email") or "").strip().lower()
    house = normalize_house(data.get("houseNumber") or "")
    phone = (data.get("phone") or "").strip()
    block = (data.get("block") or "").strip() or None

    for err in (
        validate_name(name),
        validate_email(email),
        validate_house_number(house),
        validate_phone(phone),
    ):
        if err:
            return jsonify({"error": err}), 400

    db = get_db()
    if db.residents.find_one({"house_number": house, "status": {"$ne": "removed"}}):
        return jsonify({"error": "This house number is already registered"}), 409
    if db.residents.find_one({"email": email, "status": {"$ne": "removed"}}):
        return jsonify({"error": "This email is already in use"}), 409

    doc = {
        "house_number": house,
        "name": name,
        "email": email,
        "phone": phone or None,
        "block": block,
        "status": "active",
        "account_active": False,
        "password": None,
        "created_at": datetime.utcnow(),
    }
    result = db.residents.insert_one(doc)
    doc["_id"] = result.inserted_id
    return jsonify({"resident": serialize_resident(doc)}), 201


@app.put("/api/admin/residents/<resident_id>")
@require_admin
def update_resident(admin, resident_id):
    oid = parse_object_id(resident_id)
    if not oid:
        return jsonify({"error": "Invalid resident id"}), 400

    resident = get_db().residents.find_one({"_id": oid, "status": {"$ne": "removed"}})
    if not resident:
        return jsonify({"error": "Resident not found"}), 404

    data = request.get_json(silent=True) or {}
    updates = {}
    if "name" in data:
        err = validate_name(data["name"])
        if err:
            return jsonify({"error": err}), 400
        updates["name"] = data["name"].strip()
    if "phone" in data:
        err = validate_phone(data["phone"])
        if err:
            return jsonify({"error": err}), 400
        updates["phone"] = data["phone"].strip() or None
    if "block" in data:
        updates["block"] = data["block"].strip() or None
    if "status" in data and data["status"] in ("active", "inactive"):
        updates["status"] = data["status"]

    if updates:
        updates["updated_at"] = datetime.utcnow()
        get_db().residents.update_one({"_id": oid}, {"$set": updates})

    updated = get_db().residents.find_one({"_id": oid})
    return jsonify({"resident": serialize_resident(updated)})


@app.delete("/api/admin/residents/<resident_id>")
@require_admin
def delete_resident(admin, resident_id):
    oid = parse_object_id(resident_id)
    if not oid:
        return jsonify({"error": "Invalid resident id"}), 400

    resident = get_db().residents.find_one({"_id": oid, "status": {"$ne": "removed"}})
    if not resident:
        return jsonify({"error": "Resident not found"}), 404

    pending = get_db().bills.count_documents(
        {"house_number": resident["house_number"], "status": {"$in": ["pending", "overdue", "partial"]}}
    )
    if pending > 0:
        return jsonify(
            {"error": f"Cannot delete: {pending} unpaid bill(s) exist for this house. Settle or reassign first."}
        ), 400

    get_db().residents.update_one(
        {"_id": oid},
        {"$set": {"status": "removed", "removed_at": datetime.utcnow()}},
    )
    return jsonify({"message": "Resident removed from society records"})


# ─── Admin: Bills (3–4, 6) + extras ──────────────────────────────────────────

@app.get("/api/admin/bills")
@require_admin
def list_bills(admin):
    filt = {}
    status = request.args.get("status")
    house = request.args.get("house")
    utility = request.args.get("utility")
    if status and status in BILL_STATUSES:
        filt["status"] = status
    if house:
        filt["house_number"] = normalize_house(house)
    if utility and utility in UTILITY_TYPES:
        filt["utility_type"] = utility

    bills = get_db().bills.find(filt).sort("created_at", -1)
    return jsonify({"bills": [serialize_bill(b) for b in bills]})


@app.post("/api/admin/bills")
@require_admin
def generate_bill(admin):
    data = request.get_json(silent=True) or {}
    house = normalize_house(data.get("houseNumber") or "")
    utility_type = data.get("utilityType")
    amount = data.get("amount")
    due_date = data.get("dueDate")
    billing_period = (data.get("billingPeriod") or "").strip()
    units_consumed = data.get("unitsConsumed")
    notes = (data.get("notes") or "").strip()

    if not house:
        return jsonify({"error": "House number is required"}), 400
    if not all([utility_type, amount is not None, due_date, billing_period]):
        return jsonify({"error": "All bill fields are required"}), 400
    if utility_type not in UTILITY_TYPES:
        return jsonify({"error": "Invalid utility type"}), 400

    resident = find_resident_by_house(house)
    if not resident:
        return jsonify(
            {"error": "No resident exists for this house number. Add the resident first."}
        ), 404

    try:
        amount_val = round(float(amount), 2)
        if amount_val <= 0:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({"error": "Amount must be a positive number"}), 400

    bill = {
        "resident_id": str(resident["_id"]),
        "resident_name": resident["name"],
        "resident_email": resident["email"],
        "house_number": resident["house_number"],
        "amount": amount_val,
        "due_date": due_date,
        "status": "pending",
        "utility_type": utility_type,
        "billing_period": billing_period,
        "units_consumed": max(0, int(units_consumed or 0)),
        "notes": notes or None,
        "payment_method": None,
        "created_at": datetime.utcnow(),
        "paid_at": None,
        "updated_at": datetime.utcnow(),
    }
    result = get_db().bills.insert_one(bill)
    bill["_id"] = result.inserted_id
    return jsonify({"bill": serialize_bill(bill)}), 201


@app.post("/api/admin/bills/bulk")
@require_admin
def bulk_generate_bills(admin):
    """Generate same utility bill for all active residents (e.g. monthly maintenance)."""
    data = request.get_json(silent=True) or {}
    utility_type = data.get("utilityType")
    amount = data.get("amount")
    due_date = data.get("dueDate")
    billing_period = (data.get("billingPeriod") or "").strip()
    block = (data.get("block") or "").strip()

    if not all([utility_type, amount is not None, due_date, billing_period]):
        return jsonify({"error": "All bill fields are required"}), 400
    if utility_type not in UTILITY_TYPES:
        return jsonify({"error": "Invalid utility type"}), 400

    try:
        amount_val = round(float(amount), 2)
        if amount_val <= 0:
            raise ValueError()
    except (TypeError, ValueError):
        return jsonify({"error": "Amount must be positive"}), 400

    filt = {"status": "active"}
    if block:
        filt["block"] = block
    residents = list(get_db().residents.find(filt))
    if not residents:
        return jsonify({"error": "No active residents found"}), 404

    now = datetime.utcnow()
    docs = []
    for r in residents:
        docs.append(
            {
                "resident_id": str(r["_id"]),
                "resident_name": r["name"],
                "resident_email": r["email"],
                "house_number": r["house_number"],
                "amount": amount_val,
                "due_date": due_date,
                "status": "pending",
                "utility_type": utility_type,
                "billing_period": billing_period,
                "units_consumed": 0,
                "notes": "Bulk generated",
                "payment_method": None,
                "created_at": now,
                "paid_at": None,
                "updated_at": now,
            }
        )
    result = get_db().bills.insert_many(docs)
    return jsonify({"created": len(result.inserted_ids), "houseNumbers": [d["house_number"] for d in docs]}), 201


@app.patch("/api/admin/bills/<bill_id>/status")
@require_admin
def update_payment_status(admin, bill_id):
    oid = parse_object_id(bill_id)
    if not oid:
        return jsonify({"error": "Invalid bill id"}), 400

    data = request.get_json(silent=True) or {}
    status = data.get("status")
    payment_method = data.get("paymentMethod")

    if status not in BILL_STATUSES:
        return jsonify({"error": f"Status must be one of: {', '.join(BILL_STATUSES)}"}), 400

    bill = get_db().bills.find_one({"_id": oid})
    if not bill:
        return jsonify({"error": "Bill not found"}), 404

    updates = {"status": status, "updated_at": datetime.utcnow()}
    if status == "paid":
        updates["paid_at"] = datetime.utcnow()
        if payment_method in ("cash", "bank", "online", "upi", "cheque"):
            updates["payment_method"] = payment_method
    elif status in ("pending", "overdue", "partial"):
        updates["paid_at"] = None
        if status != "partial":
            updates["payment_method"] = None

    if payment_method and status == "partial":
        updates["payment_method"] = payment_method

    get_db().bills.update_one({"_id": oid}, {"$set": updates})
    updated = get_db().bills.find_one({"_id": oid})
    return jsonify({"bill": serialize_bill(updated)})


@app.delete("/api/admin/bills/<bill_id>")
@require_admin
def delete_bill(admin, bill_id):
    oid = parse_object_id(bill_id)
    if not oid:
        return jsonify({"error": "Invalid bill id"}), 400
    result = get_db().bills.delete_one({"_id": oid})
    if not result.deleted_count:
        return jsonify({"error": "Bill not found"}), 404
    return jsonify({"message": "Bill deleted"})


@app.get("/api/admin/stats")
@require_admin
def admin_stats(admin):
    db = get_db()
    residents = db.residents.count_documents({"status": "active"})
    bills = list(db.bills.find())
    paid = [b for b in bills if b.get("status") == "paid"]
    pending = [b for b in bills if b.get("status") in ("pending", "overdue", "partial")]
    overdue = [b for b in bills if b.get("status") == "overdue"]
    by_utility = {}
    for b in pending:
        t = b.get("utility_type", "other")
        by_utility[t] = by_utility.get(t, 0) + b.get("amount", 0)

    return jsonify(
        {
            "totalResidents": residents,
            "totalBills": len(bills),
            "paidBills": len(paid),
            "pendingBills": len(pending),
            "overdueBills": len(overdue),
            "totalCollected": round(sum(b["amount"] for b in paid), 2),
            "totalOutstanding": round(sum(b["amount"] for b in pending), 2),
            "outstandingByUtility": {k: round(v, 2) for k, v in by_utility.items()},
        }
    )


# ─── Admin: Announcements & complaints ───────────────────────────────────────

@app.get("/api/admin/announcements")
@require_admin
def admin_list_announcements(admin):
    items = get_db().announcements.find().sort("created_at", -1)
    return jsonify({"announcements": [serialize_announcement(a) for a in items]})


@app.post("/api/admin/announcements")
@require_admin
def create_announcement(admin):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    body = (data.get("body") or "").strip()
    if not title or not body:
        return jsonify({"error": "Title and body are required"}), 400
    doc = {
        "title": title,
        "body": body,
        "is_published": bool(data.get("isPublished", True)),
        "created_at": datetime.utcnow(),
    }
    result = get_db().announcements.insert_one(doc)
    doc["_id"] = result.inserted_id
    return jsonify({"announcement": serialize_announcement(doc)}), 201


@app.get("/api/admin/complaints")
@require_admin
def admin_list_complaints(admin):
    status = request.args.get("status")
    filt = {}
    if status:
        filt["status"] = status
    items = get_db().complaints.find(filt).sort("created_at", -1)
    return jsonify({"complaints": [serialize_complaint(c) for c in items]})


@app.patch("/api/admin/complaints/<complaint_id>")
@require_admin
def update_complaint(admin, complaint_id):
    oid = parse_object_id(complaint_id)
    if not oid:
        return jsonify({"error": "Invalid id"}), 400
    data = request.get_json(silent=True) or {}
    status = data.get("status")
    if status not in ("open", "in-progress", "resolved", "closed"):
        return jsonify({"error": "Invalid status"}), 400
    updates = {"status": status, "updated_at": datetime.utcnow()}
    if status in ("resolved", "closed"):
        updates["resolved_at"] = datetime.utcnow()
    get_db().complaints.update_one({"_id": oid}, {"$set": updates})
    updated = get_db().complaints.find_one({"_id": oid})
    if not updated:
        return jsonify({"error": "Not found"}), 404
    return jsonify({"complaint": serialize_complaint(updated)})


# ─── Portal: Resident bills & complaints ─────────────────────────────────────

@app.get("/api/portal/bills")
@require_resident
def portal_bills(resident):
    bills = (
        get_db()
        .bills.find({"house_number": resident["house_number"]})
        .sort("created_at", -1)
    )
    return jsonify({"bills": [serialize_bill(b) for b in bills], "houseNumber": resident["house_number"]})


@app.post("/api/portal/bills/<bill_id>/pay")
@require_resident
def portal_pay_bill(resident, bill_id):
    oid = parse_object_id(bill_id)
    if not oid:
        return jsonify({"error": "Invalid bill id"}), 400

    bill = get_db().bills.find_one(
        {"_id": oid, "house_number": resident["house_number"]}
    )
    if not bill:
        return jsonify({"error": "Bill not found for your house"}), 404
    if bill.get("status") == "paid":
        return jsonify({"error": "Bill already paid"}), 400

    get_db().bills.update_one(
        {"_id": oid},
        {
            "$set": {
                "status": "paid",
                "payment_method": "online",
                "paid_at": datetime.utcnow(),
                "updated_at": datetime.utcnow(),
            }
        },
    )
    updated = get_db().bills.find_one({"_id": oid})
    return jsonify({"bill": serialize_bill(updated)})


@app.post("/api/portal/complaints")
@require_resident
def submit_complaint(resident):
    data = request.get_json(silent=True) or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    category = data.get("category") or "other"
    if not title or not description:
        return jsonify({"error": "Title and description are required"}), 400
    if category not in ("billing", "water", "electricity", "maintenance", "other"):
        category = "other"

    doc = {
        "resident_id": str(resident["_id"]),
        "resident_name": resident["name"],
        "house_number": resident["house_number"],
        "title": title,
        "description": description,
        "category": category,
        "status": "open",
        "created_at": datetime.utcnow(),
    }
    result = get_db().complaints.insert_one(doc)
    doc["_id"] = result.inserted_id
    return jsonify({"complaint": serialize_complaint(doc)}), 201


@app.get("/api/portal/complaints")
@require_resident
def portal_complaints(resident):
    items = (
        get_db()
        .complaints.find({"house_number": resident["house_number"]})
        .sort("created_at", -1)
    )
    return jsonify({"complaints": [serialize_complaint(c) for c in items]})


def mark_overdue_bills():
    today = datetime.utcnow().strftime("%Y-%m-%d")
    get_db().bills.update_many(
        {"status": "pending", "due_date": {"$lt": today}},
        {"$set": {"status": "overdue", "updated_at": datetime.utcnow()}},
    )


def init_app():
    try:
        get_db().command("ping")
        ensure_indexes()
        if ensure_admin_user():
            email = os.getenv("ADMIN_EMAIL", "admin@admin.com")
            print(f"Society Utilities ready. Admin: {email} → /static/manage/login.html")
        else:
            print("Warning: No admin account. Run: python reset_admin.py")
        seed_public_content()
        mark_overdue_bills()
    except Exception as exc:
        print(f"Warning: Startup issue ({exc}). Is MongoDB running?")


if __name__ == "__main__":
    init_app()
    port = int(os.getenv("FLASK_PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=FLASK_DEBUG)
