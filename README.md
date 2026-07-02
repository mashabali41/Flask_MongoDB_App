# Society Utilities Management System

Flask + MongoDB platform for housing societies. Bills are issued by **house number** (not meter number). The public homepage shows society information only — no admin links.

## URLs

| URL | Who |
|-----|-----|
| `/` | Public — society info, services, notices |
| `/static/portal/login.html` | Residents |
| `/static/portal/activate.html` | First-time resident activation |
| `/static/manage/login.html` | Society management (not linked from homepage) |

## Admin features

1. **Add Resident** — register house, name, email, phone, block  
2. **View Residents** — list and filter  
3. **Generate Bill** — for an existing house only  
4. **View Bills** — filter by status / house  
5. **Search by House Number** — resident profile + recent bills  
6. **Update Payment Status** — pending, paid, overdue, partial + payment method  
7. **Delete Resident** — blocked if unpaid bills exist  

### Extra features

- Bulk bill generation (e.g. monthly maintenance for all or one block)  
- Society notices (public + admin)  
- Complaint tracking (resident submit, admin resolve)  
- Auto-mark overdue bills  
- Resident portal: pay online, view house bills, submit complaints  

## Workflow

1. Admin signs in at `/static/manage/login.html` (`admin@admin.com` / `admin` by default)  
2. Admin **adds residents** with house numbers  
3. Admin **generates bills** → tied to house number  
4. Resident **activates account** (house + email must match admin record)  
5. Resident signs in and pays/views bills for their house  

## Setup

```powershell
cd flask-mongodb-app
.\venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
python app.py
```

Configure in `.env`: `SECRET_KEY`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `SOCIETY_NAME`, etc.

## API overview

- `GET /api/public/society` — public society info  
- `GET /api/public/announcements` — public notices  
- `POST /api/admin/auth/login` — management login  
- `GET|POST|PUT|DELETE /api/admin/residents` — resident CRUD  
- `GET /api/admin/residents/search?house=A-101` — search by house  
- `GET|POST /api/admin/bills` — view / generate bills  
- `POST /api/admin/bills/bulk` — bulk generate  
- `PATCH /api/admin/bills/:id/status` — update payment  
- `POST /api/portal/auth/activate` — resident activation  
- `POST /api/portal/auth/login` — resident login  
- `GET /api/portal/bills` — bills for logged-in house  
