# Tanisha Real Estate — Full-Stack Web Application

A complete, production-ready full-stack real estate platform for **Tanisha Real Estate (Kharghar, Navi Mumbai)**, built with **Flask 3**, **SQLite (WAL mode)**, and optimized static assets — preserving the luxury dark-navy & gold visual design and interactive tower/floor explorer while adding live inventory, CRM lead management, site visit scheduling, review moderation, and an authenticated Admin Portal.

## What's Inside

### Public Website (`/`)
- **Optimized Asset Pipeline**: Extracted the 7 unique images from the original 5.9 MB single-file HTML (eliminating 15 duplicate base64 blobs) into `static/images/`, shrinking initial HTML payload by >99%.
- **Interactive Tower Flythrough & Floor Explorer**: Scroll-driven facade flythrough and interactive level picker (L2–L28) synced to live database availability counts per floor tier (`garden`, `hill`, `sky`, `penthouse`).
- **Live Kharghar Inventory Explorer (`#listings`)**: Search by society/sector/title, filter by Buy/Rent, configuration, floor tier, and sector, sort by featured/price/area/newest, pagination, persistent **Shortlist** (`localStorage`), and side-by-side **Compare** modal (up to 3 homes).
- **Dedicated SEO-Friendly Property Pages (`/listings/<slug>`)**: Full gallery, specs, highlights, amenities, MahaRERA ID, live view counter, shareable link button, private tour booking form, WhatsApp CTA, and similar listings.
- **Interactive Home Loan / EMI Calculator (`#emi`)**: Live Indian Rupee formatting and SVG principal vs. interest donut breakdown.
- **Lead Capture with Reference Tickets**: Validated enquiry form (`POST /api/leads`) saved to SQLite with unique ticket numbers (`TRE-YYYY-XXXX`), one-tap pre-filled WhatsApp handoff, and downloadable text copy.
- **Site Visit Scheduler**: Book property-specific or general Kharghar tours (`POST /api/site-visits`), automatically creating a linked CRM lead.
- **Client Reviews**: Verified testimonials loaded from SQLite, plus a public submission modal held for admin approval.

### Admin CRM Portal (`/admin`)
- Session-authenticated dashboard (PBKDF2-SHA256 password hashing, hashed server-side session tokens in SQLite, `HttpOnly`/`SameSite=Lax` cookies, per-session CSRF token validation).
- **Overview**: Live KPI cards, Recent Leads table, Upcoming Site Visits, Listings by Sector chart, Lead Pipeline breakdown.
- **Listings Manager**: Create, edit, feature, delete, change status (`available`/`reserved`/`sold`/`rented`), and upload validated JPG/PNG/WEBP photos.
- **Leads Pipeline**: Search/filter by status & intent, inline status updates, internal follow-up notes, assignment, and formula-injection-safe **CSV Export** (`/api/admin/leads/export.csv`).
- **Site Visits Manager**: Confirm, complete, cancel, or remove scheduled visits.
- **Reviews Moderation**: Approve/unpublish or delete submitted reviews.
- **Settings & Security**: Update phone numbers, WhatsApp number, office addresses, hero stats, hours, and admin password.

## Quick Start (Local)

```bash
pip install -r requirements.txt
python3 app.py
```

- Public Website: `http://127.0.0.1:5050`
- Admin CRM: `http://127.0.0.1:5050/admin`
  - Default local credentials (override via env vars `ADMIN_EMAIL` / `ADMIN_PASSWORD` before first run, or change inside **Settings**):
    - Email: `admin@tanisharealestate.in`
    - Password: `Tanisha@2026`

## Environment Variables

See `.env.example` for all configurable options:
- `SECRET_KEY` — Flask secret key (set a strong random string in production)
- `DB_PATH` — SQLite file path (default `instance/tanisha.db`)
- `ADMIN_NAME`, `ADMIN_EMAIL`, `ADMIN_PASSWORD` — Initial admin seeded only when `users` is empty
- `FORCE_HTTPS_COOKIES=1` — Enable `Secure` session cookies behind HTTPS
- `HOST`, `PORT` — Server bind settings

## Production Deployment

### Vercel
Includes `vercel.json` and `api/index.py`. On Vercel, SQLite automatically uses `/tmp/tanisha.db` and uploaded files are served from `/uploads/<filename>`.

> **Note:** Serverless `/tmp` storage is ephemeral across cold starts — for persistent production leads/listings on Vercel, connect an external database (e.g. Postgres).

### Render (Blueprint)
Includes `render.yaml` for one-click deployment on Render with Gunicorn:

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/Jyotiraditya1006/tanisha-real-estate)

Or run manually on any Gunicorn-based host:

```bash
gunicorn "app:create_app()" --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60
```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

## Project Structure

```
├── app.py                   # Flask app factory, REST API, auth, CSRF, security headers
├── database.py              # SQLite schema (WAL), helpers, and Kharghar seed data
├── requirements.txt         # Python dependencies
├── Procfile                 # Production Gunicorn entrypoint
├── .env.example             # Environment variable template
├── templates/
│   ├── index.html           # Public website
│   ├── listing.html         # Property detail page
│   ├── admin.html           # Admin CRM portal
│   └── 404.html             # Branded 404 page
├── static/
│   ├── css/                 # styles.css, admin.css
│   ├── js/                  # main.js, admin.js
│   ├── images/              # Extracted & deduplicated imagery (7 files)
│   └── uploads/             # Admin-uploaded property images
└── tests/
    └── test_api.py          # End-to-end API, auth, CSRF, upload & XSS-safety tests
```

## Contact

- Tanisha Real Estate, Kharghar, Navi Mumbai
- Call / WhatsApp: +91 93206 65999
