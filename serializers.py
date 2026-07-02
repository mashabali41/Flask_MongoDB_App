from datetime import datetime

from bson import ObjectId


def serialize_doc(doc):
    if doc is None:
        return None
    result = {}
    for key, value in doc.items():
        if key == "_id":
            result["id"] = str(value)
        elif isinstance(value, ObjectId):
            result[key] = str(value)
        elif isinstance(value, datetime):
            result[key] = value.isoformat()
        else:
            result[key] = value
    result.pop("password", None)
    return result


def _camel(data, mapping):
    if not data:
        return data
    for old, new in mapping.items():
        if old in data:
            data[new] = data.pop(old)
    return data


def serialize_admin(doc):
    data = serialize_doc(doc)
    return _camel(data, {"created_at": "createdAt"})


def serialize_resident(doc):
    data = serialize_doc(doc)
    return _camel(
        data,
        {
            "house_number": "houseNumber",
            "created_at": "createdAt",
            "account_active": "accountActive",
        },
    )


def serialize_bill(doc):
    data = serialize_doc(doc)
    return _camel(
        data,
        {
            "resident_id": "residentId",
            "resident_name": "residentName",
            "house_number": "houseNumber",
            "resident_email": "residentEmail",
            "due_date": "dueDate",
            "utility_type": "utilityType",
            "billing_period": "billingPeriod",
            "units_consumed": "unitsConsumed",
            "payment_method": "paymentMethod",
            "created_at": "createdAt",
            "paid_at": "paidAt",
            "updated_at": "updatedAt",
        },
    )


def serialize_announcement(doc):
    data = serialize_doc(doc)
    return _camel(data, {"created_at": "createdAt", "is_published": "isPublished"})


def serialize_complaint(doc):
    data = serialize_doc(doc)
    return _camel(
        data,
        {
            "house_number": "houseNumber",
            "resident_name": "residentName",
            "created_at": "createdAt",
            "resolved_at": "resolvedAt",
        },
    )
