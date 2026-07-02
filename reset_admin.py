"""
Recreate the admin account from .env (use after dropping the database).

  python reset_admin.py
"""
from dotenv import load_dotenv

load_dotenv()

from bootstrap import ensure_admin_user, ensure_indexes
from database import get_db


def main():
    db = get_db()
    db.command("ping")
    ensure_indexes()
    ok = ensure_admin_user()
    email = __import__("os").getenv("ADMIN_EMAIL", "admin@admin.com")
    if ok:
        print(f"Admin ready. Sign in at /static/manage/login.html")
        print(f"  Email:    {email}")
        print(f"  Password: (value of ADMIN_PASSWORD in .env)")
    else:
        print("Failed to create admin. Check MongoDB connection.")


if __name__ == "__main__":
    main()
