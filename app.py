"""Tanisha Real Estate — Full-Stack Flask Application."""

from __future__ import annotations

import csv
import functools
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import sqlite3
import threading
import time
import urllib.parse
import uuid
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Any, Deque, Dict, List, Optional, Tuple

from flask import (
    Flask,
    Response,
    abort,
    g,
    jsonify,
    make_response,
    render_template,
    request,
    send_from_directory,
)
from werkzeug.security import check_password_hash, generate_password_hash

from database import (
    BASE_DIR,
    DEFAULT_DB_PATH,
    csv_safe,
    floor_category_for_level,
    format_inr,
    get_connection,
    init_db,
    next_lead_ref_code,
    serialize_floor_tier,
    serialize_listing,
    slugify,
    utc_now_iso,
)

SESSION_COOKIE_NAME = "tre_session"
ALLOWED_UPLOAD_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MAX_UPLOAD_BYTES = 8 * 1024 * 1024

VALID_PURPOSES = {"buy", "rent"}
VALID_INTENTS = {"buy", "sell", "rent"}
VALID_FLOOR_CATS = {"garden", "hill", "sky", "penthouse"}
VALID_LISTING_STATUSES = {"available", "reserved", "sold", "rented"}
VALID_LEAD_STATUSES = {
    "new",
    "contacted",
    "visit_scheduled",
    "negotiating",
    "closed_won",
    "closed_lost",
}
VALID_VISIT_STATUSES = {"pending", "confirmed", "completed", "cancelled"}
VALID_FURNISHING = {"Unfurnished", "Semi-Furnished", "Furnished"}


class RateLimiter:
    """Thread-safe sliding-window in-memory rate limiter."""

    def __init__(self) -> None:
        self._hits: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, max_hits: int, window_seconds: int) -> bool:
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            dq = self._hits[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            if len(dq) >= max_hits:
                return False
            dq.append(now)
            return True


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _valid_phone(phone: str) -> bool:
    digits = re.sub(r"\D", "", phone or "")
    return 10 <= len(digits) <= 15


def _valid_email(email: str) -> bool:
    if not email:
        return True
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email.strip()))


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    if not u:
        return ""
    if u.startswith("/static/") or u.startswith("https://") or u.startswith("http://"):
        return u
    return ""


def _parse_int(val: Any, default: Optional[int] = None, min_v: Optional[int] = None, max_v: Optional[int] = None) -> Optional[int]:
    if val is None or val == "":
        return default
    try:
        n = int(float(val))
    except (ValueError, TypeError):
        return default
    if min_v is not None and n < min_v:
        n = min_v
    if max_v is not None and n > max_v:
        n = max_v
    return n


def _is_valid_image_bytes(header: bytes, ext: str) -> bool:
    if ext in (".jpg", ".jpeg"):
        return header.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".webp":
        return len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def create_app(test_config: Optional[Dict[str, Any]] = None) -> Flask:
    app = Flask(
        __name__,
        template_folder=os.path.join(BASE_DIR, "templates"),
        static_folder=os.path.join(BASE_DIR, "static"),
    )

    is_vercel = bool(os.environ.get("VERCEL"))
    upload_folder = "/tmp/uploads" if is_vercel else os.path.join(BASE_DIR, "static", "uploads")
    upload_url_prefix = "/uploads" if is_vercel else "/static/uploads"
    secret = os.environ.get("SECRET_KEY") or secrets.token_hex(32)
    app.config.update(
        SECRET_KEY=secret,
        DB_PATH=os.environ.get("DB_PATH") or DEFAULT_DB_PATH,
        SESSION_DAYS=int(os.environ.get("SESSION_DAYS", "7")),
        FORCE_HTTPS_COOKIES=os.environ.get("FORCE_HTTPS_COOKIES", "0") == "1" or is_vercel,
        UPLOAD_FOLDER=upload_folder,
        UPLOAD_URL_PREFIX=upload_url_prefix,
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        RATE_LIMIT_ENABLED=True,
    )
    if test_config:
        app.config.update(test_config)

    os.makedirs(app.config["UPLOAD_FOLDER"], exist_ok=True)
    init_db(app.config["DB_PATH"])
    limiter = RateLimiter()

    def get_db() -> sqlite3.Connection:
        if "db" not in g:
            g.db = get_connection(app.config["DB_PATH"])
        return g.db

    @app.teardown_appcontext
    def close_db(exc: Optional[BaseException]) -> None:
        db = g.pop("db", None)
        if db is not None:
            db.close()

    def load_settings() -> Dict[str, str]:
        rows = get_db().execute("SELECT key, value FROM settings").fetchall()
        return {r["key"]: r["value"] for r in rows}

    def load_floor_tiers() -> List[Dict[str, Any]]:
        rows = get_db().execute("SELECT * FROM floor_tiers ORDER BY sort_order ASC").fetchall()
        return [serialize_floor_tier(r) for r in rows]

    def build_whatsapp_url(message: str, settings: Optional[Dict[str, str]] = None) -> str:
        s = settings if settings is not None else load_settings()
        phone = re.sub(r"\D", "", s.get("phone_primary_raw", "919320665999")) or "919320665999"
        return f"https://wa.me/{phone}?text={urllib.parse.quote(message)}"

    def current_session() -> Optional[Dict[str, Any]]:
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)
        if not raw_token:
            return None
        token_hash = _hash_token(raw_token)
        row = get_db().execute(
            """
            SELECT s.id AS session_id, s.csrf_token, s.expires_at,
                   u.id AS user_id, u.name, u.email, u.role
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
        if not row:
            return None
        try:
            exp = datetime.fromisoformat(row["expires_at"])
        except ValueError:
            return None
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if exp <= datetime.now(timezone.utc):
            get_db().execute("DELETE FROM sessions WHERE id = ?", (row["session_id"],))
            get_db().commit()
            return None
        return dict(row)

    def require_admin(check_csrf: bool = True):
        def decorator(fn):
            @functools.wraps(fn)
            def wrapper(*args, **kwargs):
                sess = current_session()
                if not sess:
                    return jsonify({"error": "Authentication required."}), 401
                if check_csrf and request.method in ("POST", "PUT", "PATCH", "DELETE"):
                    header_csrf = request.headers.get("X-CSRF-Token", "")
                    if not header_csrf or not hmac.compare_digest(header_csrf, sess["csrf_token"]):
                        return jsonify({"error": "Invalid or missing CSRF token."}), 403
                g.user = sess
                return fn(*args, **kwargs)
            return wrapper
        return decorator

    def check_rate(bucket: str, max_hits: int, window_seconds: int) -> bool:
        if not app.config.get("RATE_LIMIT_ENABLED", True):
            return True
        ip = request.headers.get("X-Forwarded-For", request.remote_addr or "local").split(",")[0].strip()
        return limiter.allow(f"{bucket}:{ip}", max_hits, window_seconds)

    @app.after_request
    def apply_security_headers(resp: Response) -> Response:
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
        resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        resp.headers.setdefault(
            "Permissions-Policy",
            "camera=(), microphone=(), geolocation=()",
        )
        if not resp.headers.get("Content-Security-Policy"):
            resp.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "img-src 'self' data: blob: https:; "
                "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
                "font-src 'self' https://fonts.gstatic.com data:; "
                "script-src 'self' 'unsafe-inline'; "
                "connect-src 'self'; "
                "frame-ancestors 'self';"
            )
        return resp

    @app.errorhandler(413)
    def handle_too_large(_err):
        return jsonify({"error": "File is too large. Maximum allowed size is 8 MB."}), 413

    @app.errorhandler(404)
    def handle_not_found(err):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        settings = load_settings()
        return render_template("404.html", settings=settings), 404

    # ------------------------------------------------------------------ #
    # HTML Pages                                                         #
    # ------------------------------------------------------------------ #

    @app.route("/")
    def home():
        db = get_db()
        settings = load_settings()
        floor_tiers = load_floor_tiers()
        tier_counts = {
            r["floor_category"]: r["cnt"]
            for r in db.execute(
                "SELECT floor_category, COUNT(*) AS cnt FROM listings WHERE status = 'available' GROUP BY floor_category"
            ).fetchall()
        }
        for t in floor_tiers:
            t["available_count"] = tier_counts.get(t["key"], 0)
        reviews = [
            dict(r)
            for r in db.execute(
                "SELECT id, author_name, role_or_sector, rating, quote, created_at FROM reviews WHERE verified = 1 ORDER BY id DESC"
            ).fetchall()
        ]
        sectors = [
            r["sector"]
            for r in db.execute("SELECT DISTINCT sector FROM listings ORDER BY sector ASC").fetchall()
        ]
        return render_template(
            "index.html",
            settings=settings,
            floor_tiers=floor_tiers,
            reviews=reviews,
            sectors=sectors,
        )

    @app.route("/listings/<slug>")
    def listing_detail_page(slug: str):
        db = get_db()
        row = db.execute("SELECT * FROM listings WHERE slug = ?", (slug,)).fetchone()
        if not row:
            abort(404)
        db.execute("UPDATE listings SET view_count = view_count + 1 WHERE id = ?", (row["id"],))
        db.commit()
        refreshed = db.execute("SELECT * FROM listings WHERE id = ?", (row["id"],)).fetchone()
        listing = serialize_listing(refreshed)
        settings = load_settings()
        wa_msg = (
            f"Hi {settings.get('brand_name', 'Tanisha Real Estate')}, I'm interested in "
            f"\"{listing['title']}\" ({listing['price_display']}, {listing['sector']}, Level {listing['floor_level']}). "
            f"Please share availability and site visit slots."
        )
        similar_rows = db.execute(
            """
            SELECT * FROM listings
            WHERE id != ? AND status = 'available' AND (purpose = ? OR sector = ?)
            ORDER BY (sector = ?) DESC, featured DESC, id DESC
            LIMIT 3
            """,
            (listing["id"], listing["purpose"], listing["sector"], listing["sector"]),
        ).fetchall()
        similar = [serialize_listing(r) for r in similar_rows]
        return render_template(
            "listing.html",
            listing=listing,
            similar=similar,
            settings=settings,
            whatsapp_url=build_whatsapp_url(wa_msg, settings),
        )

    @app.route("/admin")
    def admin_page():
        settings = load_settings()
        return render_template("admin.html", settings=settings)

    # ------------------------------------------------------------------ #
    # Public API                                                         #
    # ------------------------------------------------------------------ #

    @app.route("/api/health")
    def api_health():
        db = get_db()
        counts = {
            "listings": db.execute("SELECT COUNT(*) FROM listings").fetchone()[0],
            "available_listings": db.execute(
                "SELECT COUNT(*) FROM listings WHERE status = 'available'"
            ).fetchone()[0],
            "leads": db.execute("SELECT COUNT(*) FROM leads").fetchone()[0],
        }
        return jsonify({"status": "ok", "time": utc_now_iso(), "counts": counts})

    @app.route("/api/meta")
    def api_meta():
        db = get_db()
        settings = load_settings()
        floor_tiers = load_floor_tiers()
        tier_counts = {
            r["floor_category"]: r["cnt"]
            for r in db.execute(
                "SELECT floor_category, COUNT(*) AS cnt FROM listings WHERE status = 'available' GROUP BY floor_category"
            ).fetchall()
        }
        for t in floor_tiers:
            t["available_count"] = tier_counts.get(t["key"], 0)
        sectors = [
            r["sector"]
            for r in db.execute("SELECT DISTINCT sector FROM listings ORDER BY sector ASC").fetchall()
        ]
        property_types = [
            r["property_type"]
            for r in db.execute("SELECT DISTINCT property_type FROM listings ORDER BY property_type ASC").fetchall()
        ]
        summary = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available,
                SUM(CASE WHEN purpose = 'buy' AND status = 'available' THEN 1 ELSE 0 END) AS for_sale,
                SUM(CASE WHEN purpose = 'rent' AND status = 'available' THEN 1 ELSE 0 END) AS for_rent
            FROM listings
            """
        ).fetchone()
        return jsonify(
            {
                "settings": settings,
                "floor_tiers": floor_tiers,
                "sectors": sectors,
                "property_types": property_types,
                "summary": {k: int(summary[k] or 0) for k in ("total", "available", "for_sale", "for_rent")},
            }
        )

    @app.route("/api/listings")
    def api_list_listings():
        db = get_db()
        clauses: List[str] = []
        params: List[Any] = []

        purpose = request.args.get("purpose", "").strip().lower()
        if purpose in VALID_PURPOSES:
            clauses.append("purpose = ?")
            params.append(purpose)

        prop_type = request.args.get("property_type", "").strip()
        if prop_type and prop_type.lower() != "all":
            clauses.append("property_type = ?")
            params.append(prop_type)

        floor_cat = request.args.get("floor_category", "").strip().lower()
        if floor_cat in VALID_FLOOR_CATS:
            clauses.append("floor_category = ?")
            params.append(floor_cat)

        sector = request.args.get("sector", "").strip()
        if sector and sector.lower() != "all":
            clauses.append("sector = ?")
            params.append(sector)

        furnishing = request.args.get("furnishing", "").strip()
        if furnishing in VALID_FURNISHING:
            clauses.append("furnishing = ?")
            params.append(furnishing)

        status = request.args.get("status", "available").strip().lower()
        if status == "all":
            pass
        elif status in VALID_LISTING_STATUSES:
            clauses.append("status = ?")
            params.append(status)

        if request.args.get("featured", "").lower() in ("1", "true", "yes"):
            clauses.append("featured = 1")

        min_price = _parse_int(request.args.get("min_price"))
        if min_price is not None and min_price >= 0:
            clauses.append("price >= ?")
            params.append(min_price)

        max_price = _parse_int(request.args.get("max_price"))
        if max_price is not None and max_price > 0:
            clauses.append("price <= ?")
            params.append(max_price)

        ids_param = request.args.get("ids", "").strip()
        if ids_param:
            id_list = [i for i in (_parse_int(x) for x in ids_param.split(",")) if i is not None and i > 0]
            if id_list:
                placeholders = ",".join("?" for _ in id_list)
                clauses.append(f"id IN ({placeholders})")
                params.extend(id_list)
            else:
                return jsonify({"items": [], "total": 0, "page": 1, "limit": 12, "pages": 0})

        q = request.args.get("q", "").strip()
        if q:
            like = f"%{q}%"
            clauses.append(
                "(title LIKE ? OR sector LIKE ? OR society_name LIKE ? OR property_type LIKE ? OR description LIKE ?)"
            )
            params.extend([like, like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

        sort = request.args.get("sort", "featured").strip().lower()
        order_map = {
            "featured": "featured DESC, CASE WHEN status='available' THEN 0 ELSE 1 END ASC, id DESC",
            "price_asc": "price ASC, id DESC",
            "price_desc": "price DESC, id DESC",
            "newest": "created_at DESC, id DESC",
            "area_desc": "area_sqft DESC, id DESC",
            "views": "view_count DESC, id DESC",
        }
        order_sql = order_map.get(sort, order_map["featured"])

        page = _parse_int(request.args.get("page"), default=1, min_v=1) or 1
        limit = _parse_int(request.args.get("limit"), default=12, min_v=1, max_v=50) or 12
        offset = (page - 1) * limit

        total = db.execute(f"SELECT COUNT(*) FROM listings {where_sql}", params).fetchone()[0]
        rows = db.execute(
            f"SELECT * FROM listings {where_sql} ORDER BY {order_sql} LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
        pages = (total + limit - 1) // limit if total else 0
        return jsonify(
            {
                "items": [serialize_listing(r) for r in rows],
                "total": total,
                "page": page,
                "limit": limit,
                "pages": pages,
            }
        )

    @app.route("/api/listings/<id_or_slug>")
    def api_get_listing(id_or_slug: str):
        db = get_db()
        if id_or_slug.isdigit():
            row = db.execute("SELECT * FROM listings WHERE id = ?", (int(id_or_slug),)).fetchone()
        else:
            row = db.execute("SELECT * FROM listings WHERE slug = ?", (id_or_slug,)).fetchone()
        if not row:
            return jsonify({"error": "Listing not found."}), 404
        if request.args.get("track", "1") != "0":
            db.execute("UPDATE listings SET view_count = view_count + 1 WHERE id = ?", (row["id"],))
            db.commit()
            row = db.execute("SELECT * FROM listings WHERE id = ?", (row["id"],)).fetchone()
        data = serialize_listing(row)
        settings = load_settings()
        wa_msg = (
            f"Hi {settings.get('brand_name', 'Tanisha Real Estate')}, I'm interested in "
            f"\"{data['title']}\" ({data['price_display']}, {data['sector']}). Please share details."
        )
        data["whatsapp_url"] = build_whatsapp_url(wa_msg, settings)
        return jsonify(data)

    @app.route("/api/reviews", methods=["GET"])
    def api_list_reviews():
        rows = get_db().execute(
            "SELECT id, author_name, role_or_sector, rating, quote, created_at FROM reviews WHERE verified = 1 ORDER BY id DESC"
        ).fetchall()
        return jsonify({"items": [dict(r) for r in rows]})

    @app.route("/api/reviews", methods=["POST"])
    def api_submit_review():
        if not check_rate("reviews", 5, 3600):
            return jsonify({"error": "Too many review submissions. Please try again later."}), 429
        data = request.get_json(silent=True) or {}
        author = str(data.get("author_name", "")).strip()[:80]
        role = str(data.get("role_or_sector", "")).strip()[:80]
        quote = str(data.get("quote", "")).strip()[:800]
        rating = _parse_int(data.get("rating"), default=5, min_v=1, max_v=5) or 5

        if len(author) < 2:
            return jsonify({"error": "Please enter your name."}), 400
        if len(quote) < 12:
            return jsonify({"error": "Please share a brief review (at least 12 characters)."}), 400

        db = get_db()
        cur = db.execute(
            """
            INSERT INTO reviews (author_name, role_or_sector, rating, quote, verified, created_at)
            VALUES (?, ?, ?, ?, 0, ?)
            """,
            (author, role, rating, quote, utc_now_iso()),
        )
        db.commit()
        return (
            jsonify(
                {
                    "id": cur.lastrowid,
                    "message": "Thank you! Your review has been submitted for approval.",
                }
            ),
            201,
        )

    @app.route("/api/leads", methods=["POST"])
    def api_create_lead():
        if not check_rate("leads", 20, 3600):
            return jsonify({"error": "Too many enquiries submitted. Please call or WhatsApp us directly."}), 429
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()[:100]
        phone = str(data.get("phone", "")).strip()[:30]
        email = str(data.get("email", "")).strip()[:120]
        intent = str(data.get("intent", "buy")).strip().lower()
        property_type = str(data.get("property_type", "")).strip()[:60]
        preferred_area = str(data.get("preferred_area", "")).strip()[:120]
        budget = str(data.get("budget", "")).strip()[:80]
        message = str(data.get("message", "")).strip()[:1200]
        source = str(data.get("source", "enquiry_form")).strip()[:40]
        listing_id = _parse_int(data.get("listing_id"))
        floor_level = _parse_int(data.get("floor_level"), min_v=1, max_v=60)

        if intent not in VALID_INTENTS:
            return jsonify({"error": "Intent must be buy, sell, or rent."}), 400
        if len(name) < 2:
            return jsonify({"error": "Please enter your name."}), 400
        if not _valid_phone(phone):
            return jsonify({"error": "Please enter a valid 10-digit phone or WhatsApp number."}), 400
        if not _valid_email(email):
            return jsonify({"error": "Please enter a valid email address."}), 400

        db = get_db()
        listing_title = None
        if listing_id:
            lrow = db.execute("SELECT id, title FROM listings WHERE id = ?", (listing_id,)).fetchone()
            if not lrow:
                listing_id = None
            else:
                listing_title = lrow["title"]

        ref_code = next_lead_ref_code(db)
        now = utc_now_iso()
        cur = db.execute(
            """
            INSERT INTO leads
                (ref_code, name, phone, email, intent, property_type, preferred_area,
                 budget, message, listing_id, floor_level, source, status, notes,
                 assigned_to, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'new', '', '', ?, ?)
            """,
            (
                ref_code,
                name,
                phone,
                email,
                intent,
                property_type,
                preferred_area,
                budget,
                message,
                listing_id,
                floor_level,
                source,
                now,
                now,
            ),
        )
        db.commit()

        verb = {"sell": "sell my property", "rent": "rent a home"}.get(intent, "buy a home")
        parts = [f"Hi Tanisha Real Estate, I want to {verb} in Kharghar."]
        if listing_title:
            parts.append(f"Property: {listing_title}.")
        if property_type and property_type.lower() != "not sure yet":
            parts.append(f"Looking for: {property_type}.")
        if floor_level:
            parts.append(f"Preferred floor: Level {floor_level}.")
        if preferred_area:
            parts.append(f"Preferred area: {preferred_area}.")
        if budget:
            parts.append(f"Budget: {budget}.")
        if message:
            parts.append(f"Note: {message}")
        parts.append(f"Name: {name} | Phone: {phone} | Ref: {ref_code}")
        wa_text = " ".join(parts)

        return (
            jsonify(
                {
                    "id": cur.lastrowid,
                    "ref_code": ref_code,
                    "status": "new",
                    "whatsapp_url": build_whatsapp_url(wa_text),
                    "summary_text": wa_text,
                    "message": "Your enquiry has been saved. Our Kharghar team will reach out shortly.",
                }
            ),
            201,
        )

    @app.route("/api/site-visits", methods=["POST"])
    def api_create_site_visit():
        if not check_rate("visits", 15, 3600):
            return jsonify({"error": "Too many visit requests. Please call us directly."}), 429
        data = request.get_json(silent=True) or {}
        name = str(data.get("name", "")).strip()[:100]
        phone = str(data.get("phone", "")).strip()[:30]
        email = str(data.get("email", "")).strip()[:120]
        preferred_date = str(data.get("preferred_date", "")).strip()[:20]
        preferred_time = str(data.get("preferred_time", "")).strip()[:40]
        notes = str(data.get("notes", "")).strip()[:800]
        listing_id = _parse_int(data.get("listing_id"))

        if len(name) < 2:
            return jsonify({"error": "Please enter your name."}), 400
        if not _valid_phone(phone):
            return jsonify({"error": "Please enter a valid phone number."}), 400
        if not _valid_email(email):
            return jsonify({"error": "Please enter a valid email address."}), 400
        if not re.match(r"^\d{4}-\d{2}-\d{2}$", preferred_date):
            return jsonify({"error": "Please pick a valid visit date."}), 400
        if not preferred_time:
            return jsonify({"error": "Please select a preferred time slot."}), 400

        db = get_db()
        listing_title = None
        intent = "buy"
        if listing_id:
            lrow = db.execute("SELECT id, title, purpose FROM listings WHERE id = ?", (listing_id,)).fetchone()
            if lrow:
                listing_title = lrow["title"]
                intent = lrow["purpose"]
            else:
                listing_id = None

        ref_code = next_lead_ref_code(db)
        now = utc_now_iso()
        lead_cur = db.execute(
            """
            INSERT INTO leads
                (ref_code, name, phone, email, intent, property_type, preferred_area,
                 budget, message, listing_id, floor_level, source, status, notes,
                 assigned_to, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, '', ?, '', ?, ?, NULL, 'site_visit', 'visit_scheduled', ?, '', ?, ?)
            """,
            (
                ref_code,
                name,
                phone,
                email,
                intent,
                listing_title or "Kharghar site visit",
                f"Requested site visit on {preferred_date} ({preferred_time}). {notes}".strip(),
                listing_id,
                f"Site visit requested for {preferred_date} at {preferred_time}.",
                now,
                now,
            ),
        )
        visit_cur = db.execute(
            """
            INSERT INTO site_visits
                (lead_id, listing_id, name, phone, email, preferred_date, preferred_time,
                 notes, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)
            """,
            (
                lead_cur.lastrowid,
                listing_id,
                name,
                phone,
                email,
                preferred_date,
                preferred_time,
                notes,
                now,
                now,
            ),
        )
        db.commit()

        wa_msg = (
            f"Hi Tanisha Real Estate, I'd like to confirm a site visit on {preferred_date} ({preferred_time})"
            + (f" for \"{listing_title}\"" if listing_title else "")
            + f". Name: {name}, Phone: {phone}, Ref: {ref_code}."
        )
        return (
            jsonify(
                {
                    "id": visit_cur.lastrowid,
                    "lead_ref": ref_code,
                    "status": "pending",
                    "whatsapp_url": build_whatsapp_url(wa_msg),
                    "message": "Site visit requested! We'll confirm shortly by phone or WhatsApp.",
                }
            ),
            201,
        )

    # ------------------------------------------------------------------ #
    # Auth API                                                           #
    # ------------------------------------------------------------------ #

    @app.route("/api/auth/login", methods=["POST"])
    def api_login():
        if not check_rate("login", 15, 300):
            return jsonify({"error": "Too many login attempts. Please wait a few minutes."}), 429
        data = request.get_json(silent=True) or {}
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))
        if not email or not password:
            return jsonify({"error": "Email and password are required."}), 400

        db = get_db()
        user = db.execute("SELECT * FROM users WHERE email = ?", (email,)).fetchone()
        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Invalid email or password."}), 401

        raw_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(24)
        now = datetime.now(timezone.utc)
        expires = now + timedelta(days=app.config["SESSION_DAYS"])
        db.execute(
            """
            INSERT INTO sessions (token_hash, user_id, csrf_token, expires_at, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                _hash_token(raw_token),
                user["id"],
                csrf_token,
                expires.replace(microsecond=0).isoformat(),
                now.replace(microsecond=0).isoformat(),
            ),
        )
        db.commit()

        resp = make_response(
            jsonify(
                {
                    "user": {
                        "id": user["id"],
                        "name": user["name"],
                        "email": user["email"],
                        "role": user["role"],
                    },
                    "csrf_token": csrf_token,
                }
            )
        )
        resp.set_cookie(
            SESSION_COOKIE_NAME,
            raw_token,
            max_age=app.config["SESSION_DAYS"] * 86400,
            httponly=True,
            samesite="Lax",
            secure=app.config["FORCE_HTTPS_COOKIES"],
            path="/",
        )
        return resp

    @app.route("/api/auth/logout", methods=["POST"])
    def api_logout():
        raw_token = request.cookies.get(SESSION_COOKIE_NAME)
        if raw_token:
            db = get_db()
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(raw_token),))
            db.commit()
        resp = make_response(jsonify({"ok": True}))
        resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
        return resp

    @app.route("/api/auth/me")
    def api_me():
        sess = current_session()
        if not sess:
            return jsonify({"error": "Not authenticated."}), 401
        return jsonify(
            {
                "user": {
                    "id": sess["user_id"],
                    "name": sess["name"],
                    "email": sess["email"],
                    "role": sess["role"],
                },
                "csrf_token": sess["csrf_token"],
            }
        )

    @app.route("/api/auth/password", methods=["POST"])
    @require_admin()
    def api_change_password():
        data = request.get_json(silent=True) or {}
        current_pw = str(data.get("current_password", ""))
        new_pw = str(data.get("new_password", ""))
        if len(new_pw) < 8:
            return jsonify({"error": "New password must be at least 8 characters long."}), 400
        db = get_db()
        user = db.execute("SELECT * FROM users WHERE id = ?", (g.user["user_id"],)).fetchone()
        if not user or not check_password_hash(user["password_hash"], current_pw):
            return jsonify({"error": "Current password is incorrect."}), 400
        db.execute(
            "UPDATE users SET password_hash = ? WHERE id = ?",
            (generate_password_hash(new_pw, method="pbkdf2:sha256:600000"), user["id"]),
        )
        db.commit()
        return jsonify({"ok": True, "message": "Password updated successfully."})

    # ------------------------------------------------------------------ #
    # Admin API                                                          #
    # ------------------------------------------------------------------ #

    @app.route("/api/admin/dashboard")
    @require_admin(check_csrf=False)
    def api_admin_dashboard():
        db = get_db()
        listing_stats = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'available' THEN 1 ELSE 0 END) AS available,
                SUM(CASE WHEN status = 'sold' THEN 1 ELSE 0 END) AS sold,
                SUM(CASE WHEN status = 'rented' THEN 1 ELSE 0 END) AS rented,
                SUM(CASE WHEN purpose = 'buy' THEN 1 ELSE 0 END) AS buy_count,
                SUM(CASE WHEN purpose = 'rent' THEN 1 ELSE 0 END) AS rent_count,
                COALESCE(SUM(view_count), 0) AS total_views
            FROM listings
            """
        ).fetchone()
        lead_stats = db.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) AS new_count,
                SUM(CASE WHEN status = 'visit_scheduled' THEN 1 ELSE 0 END) AS visit_count,
                SUM(CASE WHEN status = 'closed_won' THEN 1 ELSE 0 END) AS won_count
            FROM leads
            """
        ).fetchone()
        pending_visits = db.execute(
            "SELECT COUNT(*) FROM site_visits WHERE status IN ('pending', 'confirmed')"
        ).fetchone()[0]
        pending_reviews = db.execute(
            "SELECT COUNT(*) FROM reviews WHERE verified = 0"
        ).fetchone()[0]

        leads_by_status = [
            dict(r)
            for r in db.execute(
                "SELECT status, COUNT(*) AS count FROM leads GROUP BY status ORDER BY count DESC"
            ).fetchall()
        ]
        leads_by_intent = [
            dict(r)
            for r in db.execute(
                "SELECT intent, COUNT(*) AS count FROM leads GROUP BY intent ORDER BY count DESC"
            ).fetchall()
        ]
        listings_by_sector = [
            dict(r)
            for r in db.execute(
                "SELECT sector, COUNT(*) AS count FROM listings GROUP BY sector ORDER BY count DESC LIMIT 8"
            ).fetchall()
        ]
        recent_leads = [
            dict(r)
            for r in db.execute(
                """
                SELECT l.id, l.ref_code, l.name, l.phone, l.intent, l.property_type,
                       l.preferred_area, l.budget, l.status, l.created_at, li.title AS listing_title
                FROM leads l
                LEFT JOIN listings li ON li.id = l.listing_id
                ORDER BY l.created_at DESC, l.id DESC
                LIMIT 6
                """
            ).fetchall()
        ]
        upcoming_visits = [
            dict(r)
            for r in db.execute(
                """
                SELECT v.*, li.title AS listing_title
                FROM site_visits v
                LEFT JOIN listings li ON li.id = v.listing_id
                WHERE v.status IN ('pending', 'confirmed')
                ORDER BY v.preferred_date ASC, v.id DESC
                LIMIT 5
                """
            ).fetchall()
        ]
        return jsonify(
            {
                "kpis": {
                    "total_listings": int(listing_stats["total"] or 0),
                    "available_listings": int(listing_stats["available"] or 0),
                    "buy_listings": int(listing_stats["buy_count"] or 0),
                    "rent_listings": int(listing_stats["rent_count"] or 0),
                    "sold_rented": int((listing_stats["sold"] or 0) + (listing_stats["rented"] or 0)),
                    "total_views": int(listing_stats["total_views"] or 0),
                    "total_leads": int(lead_stats["total"] or 0),
                    "new_leads": int(lead_stats["new_count"] or 0),
                    "won_leads": int(lead_stats["won_count"] or 0),
                    "pending_visits": int(pending_visits or 0),
                    "pending_reviews": int(pending_reviews or 0),
                },
                "leads_by_status": leads_by_status,
                "leads_by_intent": leads_by_intent,
                "listings_by_sector": listings_by_sector,
                "recent_leads": recent_leads,
                "upcoming_visits": upcoming_visits,
            }
        )

    def _validate_listing_payload(data: Dict[str, Any], existing: Optional[sqlite3.Row] = None) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
        title = str(data.get("title", existing["title"] if existing else "")).strip()[:160]
        if len(title) < 4:
            return None, "Listing title must be at least 4 characters."

        purpose = str(data.get("purpose", existing["purpose"] if existing else "buy")).strip().lower()
        if purpose not in VALID_PURPOSES:
            return None, "Purpose must be 'buy' or 'rent'."

        property_type = str(data.get("property_type", existing["property_type"] if existing else "2 BHK")).strip()[:40]
        floor_level = _parse_int(data.get("floor_level", existing["floor_level"] if existing else 10), default=10, min_v=1, max_v=60) or 10
        total_floors = _parse_int(data.get("total_floors", existing["total_floors"] if existing else 28), default=28, min_v=floor_level, max_v=80) or 28
        floor_category = str(data.get("floor_category", "")).strip().lower()
        if floor_category not in VALID_FLOOR_CATS:
            floor_category = floor_category_for_level(floor_level)

        sector = str(data.get("sector", existing["sector"] if existing else "")).strip()[:60]
        if not sector:
            return None, "Sector is required."

        price = _parse_int(data.get("price", existing["price"] if existing else None), default=None, min_v=1)
        if not price:
            return None, "A valid positive price is required."

        area_sqft = _parse_int(data.get("area_sqft", existing["area_sqft"] if existing else None), default=None, min_v=100, max_v=50000)
        if not area_sqft:
            return None, "A valid area (sq ft) is required."

        status = str(data.get("status", existing["status"] if existing else "available")).strip().lower()
        if status not in VALID_LISTING_STATUSES:
            return None, "Invalid listing status."

        furnishing = str(data.get("furnishing", existing["furnishing"] if existing else "Semi-Furnished")).strip()
        if furnishing not in VALID_FURNISHING:
            furnishing = "Semi-Furnished"

        raw_highlights = data.get("highlights")
        if raw_highlights is None and existing:
            highlights = json.loads(existing["highlights_json"] or "[]")
        elif isinstance(raw_highlights, str):
            highlights = [h.strip() for h in raw_highlights.splitlines() if h.strip()][:12]
        elif isinstance(raw_highlights, list):
            highlights = [str(h).strip() for h in raw_highlights if str(h).strip()][:12]
        else:
            highlights = []

        raw_amenities = data.get("amenities")
        if raw_amenities is None and existing:
            amenities = json.loads(existing["amenities_json"] or "[]")
        elif isinstance(raw_amenities, str):
            amenities = [a.strip() for a in raw_amenities.split(",") if a.strip()][:20]
        elif isinstance(raw_amenities, list):
            amenities = [str(a).strip() for a in raw_amenities if str(a).strip()][:20]
        else:
            amenities = []

        raw_images = data.get("images")
        if raw_images is None and existing:
            images = json.loads(existing["images_json"] or "[]")
        elif isinstance(raw_images, list):
            images = [u for u in (_safe_url(str(x)) for x in raw_images) if u][:10]
        else:
            images = []
        if not images:
            images = ["/static/images/living-room.jpg"]

        return {
            "title": title,
            "purpose": purpose,
            "property_type": property_type,
            "floor_category": floor_category,
            "floor_level": floor_level,
            "total_floors": total_floors,
            "sector": sector,
            "society_name": str(data.get("society_name", existing["society_name"] if existing else "")).strip()[:100],
            "price": price,
            "price_display": format_inr(price, purpose),
            "deposit": _parse_int(data.get("deposit", existing["deposit"] if existing else 0), default=0, min_v=0) or 0,
            "area_sqft": area_sqft,
            "bedrooms": _parse_int(data.get("bedrooms", existing["bedrooms"] if existing else 2), default=2, min_v=0, max_v=12) or 2,
            "bathrooms": _parse_int(data.get("bathrooms", existing["bathrooms"] if existing else 2), default=2, min_v=1, max_v=12) or 2,
            "parking": str(data.get("parking", existing["parking"] if existing else "1 Covered")).strip()[:40],
            "furnishing": furnishing,
            "possession": str(data.get("possession", existing["possession"] if existing else "Ready to Move")).strip()[:60],
            "facing": str(data.get("facing", existing["facing"] if existing else "East")).strip()[:40],
            "rera_id": str(data.get("rera_id", existing["rera_id"] if existing else "")).strip()[:40],
            "status": status,
            "featured": 1 if data.get("featured", bool(existing["featured"]) if existing else False) else 0,
            "description": str(data.get("description", existing["description"] if existing else "")).strip()[:3000],
            "highlights_json": json.dumps(highlights),
            "amenities_json": json.dumps(amenities),
            "images_json": json.dumps(images),
        }, None

    def _unique_slug(db: sqlite3.Connection, base: str, exclude_id: Optional[int] = None) -> str:
        slug = slugify(base)
        candidate = slug
        i = 2
        while True:
            if exclude_id is None:
                row = db.execute("SELECT 1 FROM listings WHERE slug = ?", (candidate,)).fetchone()
            else:
                row = db.execute("SELECT 1 FROM listings WHERE slug = ? AND id != ?", (candidate, exclude_id)).fetchone()
            if not row:
                return candidate
            candidate = f"{slug}-{i}"
            i += 1

    @app.route("/api/admin/listings", methods=["GET"])
    @require_admin(check_csrf=False)
    def api_admin_list_listings():
        db = get_db()
        rows = db.execute("SELECT * FROM listings ORDER BY updated_at DESC, id DESC").fetchall()
        return jsonify({"items": [serialize_listing(r) for r in rows]})

    @app.route("/api/admin/listings", methods=["POST"])
    @require_admin()
    def api_admin_create_listing():
        data = request.get_json(silent=True) or {}
        cleaned, err = _validate_listing_payload(data)
        if err or cleaned is None:
            return jsonify({"error": err or "Invalid listing data."}), 400
        db = get_db()
        slug = _unique_slug(db, f"{cleaned['title']}-{cleaned['sector']}")
        now = utc_now_iso()
        cur = db.execute(
            """
            INSERT INTO listings
                (slug, title, purpose, property_type, floor_category, floor_level,
                 total_floors, sector, society_name, price, price_display, deposit,
                 area_sqft, bedrooms, bathrooms, parking, furnishing, possession,
                 facing, rera_id, status, featured, description, highlights_json,
                 amenities_json, images_json, view_count, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
            """,
            (
                slug,
                cleaned["title"],
                cleaned["purpose"],
                cleaned["property_type"],
                cleaned["floor_category"],
                cleaned["floor_level"],
                cleaned["total_floors"],
                cleaned["sector"],
                cleaned["society_name"],
                cleaned["price"],
                cleaned["price_display"],
                cleaned["deposit"],
                cleaned["area_sqft"],
                cleaned["bedrooms"],
                cleaned["bathrooms"],
                cleaned["parking"],
                cleaned["furnishing"],
                cleaned["possession"],
                cleaned["facing"],
                cleaned["rera_id"],
                cleaned["status"],
                cleaned["featured"],
                cleaned["description"],
                cleaned["highlights_json"],
                cleaned["amenities_json"],
                cleaned["images_json"],
                now,
                now,
            ),
        )
        db.commit()
        row = db.execute("SELECT * FROM listings WHERE id = ?", (cur.lastrowid,)).fetchone()
        return jsonify(serialize_listing(row)), 201

    @app.route("/api/admin/listings/<int:listing_id>", methods=["PUT", "PATCH"])
    @require_admin()
    def api_admin_update_listing(listing_id: int):
        db = get_db()
        existing = db.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Listing not found."}), 404
        data = request.get_json(silent=True) or {}
        cleaned, err = _validate_listing_payload(data, existing=existing)
        if err or cleaned is None:
            return jsonify({"error": err or "Invalid listing data."}), 400
        now = utc_now_iso()
        db.execute(
            """
            UPDATE listings SET
                title = ?, purpose = ?, property_type = ?, floor_category = ?, floor_level = ?,
                total_floors = ?, sector = ?, society_name = ?, price = ?, price_display = ?,
                deposit = ?, area_sqft = ?, bedrooms = ?, bathrooms = ?, parking = ?,
                furnishing = ?, possession = ?, facing = ?, rera_id = ?, status = ?,
                featured = ?, description = ?, highlights_json = ?, amenities_json = ?,
                images_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                cleaned["title"],
                cleaned["purpose"],
                cleaned["property_type"],
                cleaned["floor_category"],
                cleaned["floor_level"],
                cleaned["total_floors"],
                cleaned["sector"],
                cleaned["society_name"],
                cleaned["price"],
                cleaned["price_display"],
                cleaned["deposit"],
                cleaned["area_sqft"],
                cleaned["bedrooms"],
                cleaned["bathrooms"],
                cleaned["parking"],
                cleaned["furnishing"],
                cleaned["possession"],
                cleaned["facing"],
                cleaned["rera_id"],
                cleaned["status"],
                cleaned["featured"],
                cleaned["description"],
                cleaned["highlights_json"],
                cleaned["amenities_json"],
                cleaned["images_json"],
                now,
                listing_id,
            ),
        )
        db.commit()
        row = db.execute("SELECT * FROM listings WHERE id = ?", (listing_id,)).fetchone()
        return jsonify(serialize_listing(row))

    @app.route("/api/admin/listings/<int:listing_id>", methods=["DELETE"])
    @require_admin()
    def api_admin_delete_listing(listing_id: int):
        db = get_db()
        cur = db.execute("DELETE FROM listings WHERE id = ?", (listing_id,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Listing not found."}), 404
        return jsonify({"ok": True})

    @app.route("/uploads/<path:filename>")
    def serve_uploaded_file(filename: str):
        return send_from_directory(app.config["UPLOAD_FOLDER"], filename)

    @app.route("/api/admin/uploads", methods=["POST"])
    @require_admin()
    def api_admin_upload():
        file = request.files.get("file")
        if not file or not file.filename:
            return jsonify({"error": "No image file provided."}), 400
        ext = os.path.splitext(file.filename)[1].lower()
        if ext not in ALLOWED_UPLOAD_EXTS:
            return jsonify({"error": "Only JPG, PNG, and WEBP images are allowed."}), 400
        content = file.read(MAX_UPLOAD_BYTES + 1)
        if len(content) > MAX_UPLOAD_BYTES:
            return jsonify({"error": "File exceeds 8 MB limit."}), 413
        if not _is_valid_image_bytes(content[:16], ext):
            return jsonify({"error": "Uploaded file is not a valid image."}), 400
        filename = f"{uuid.uuid4().hex}{ext}"
        dest = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        with open(dest, "wb") as out:
            out.write(content)
        prefix = app.config.get("UPLOAD_URL_PREFIX", "/static/uploads").rstrip("/")
        return jsonify({"url": f"{prefix}/{filename}", "filename": filename}), 201

    @app.route("/api/admin/leads", methods=["GET"])
    @require_admin(check_csrf=False)
    def api_admin_list_leads():
        db = get_db()
        clauses: List[str] = []
        params: List[Any] = []
        status = request.args.get("status", "").strip().lower()
        if status in VALID_LEAD_STATUSES:
            clauses.append("l.status = ?")
            params.append(status)
        intent = request.args.get("intent", "").strip().lower()
        if intent in VALID_INTENTS:
            clauses.append("l.intent = ?")
            params.append(intent)
        q = request.args.get("q", "").strip()
        if q:
            like = f"%{q}%"
            clauses.append(
                "(l.name LIKE ? OR l.phone LIKE ? OR l.ref_code LIKE ? OR l.preferred_area LIKE ? OR l.email LIKE ?)"
            )
            params.extend([like, like, like, like, like])
        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = db.execute(
            f"""
            SELECT l.*, li.title AS listing_title, li.slug AS listing_slug
            FROM leads l
            LEFT JOIN listings li ON li.id = l.listing_id
            {where_sql}
            ORDER BY l.created_at DESC, l.id DESC
            """,
            params,
        ).fetchall()
        return jsonify({"items": [dict(r) for r in rows]})

    @app.route("/api/admin/leads/<int:lead_id>", methods=["PATCH", "PUT"])
    @require_admin()
    def api_admin_update_lead(lead_id: int):
        db = get_db()
        existing = db.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Lead not found."}), 404
        data = request.get_json(silent=True) or {}
        status = str(data.get("status", existing["status"])).strip().lower()
        if status not in VALID_LEAD_STATUSES:
            return jsonify({"error": "Invalid lead status."}), 400
        notes = str(data.get("notes", existing["notes"])).strip()[:2000]
        assigned_to = str(data.get("assigned_to", existing["assigned_to"])).strip()[:80]
        db.execute(
            "UPDATE leads SET status = ?, notes = ?, assigned_to = ?, updated_at = ? WHERE id = ?",
            (status, notes, assigned_to, utc_now_iso(), lead_id),
        )
        db.commit()
        row = db.execute(
            """
            SELECT l.*, li.title AS listing_title, li.slug AS listing_slug
            FROM leads l
            LEFT JOIN listings li ON li.id = l.listing_id
            WHERE l.id = ?
            """,
            (lead_id,),
        ).fetchone()
        return jsonify(dict(row))

    @app.route("/api/admin/leads/<int:lead_id>", methods=["DELETE"])
    @require_admin()
    def api_admin_delete_lead(lead_id: int):
        db = get_db()
        cur = db.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Lead not found."}), 404
        return jsonify({"ok": True})

    @app.route("/api/admin/leads/export.csv")
    @require_admin(check_csrf=False)
    def api_admin_export_leads_csv():
        db = get_db()
        rows = db.execute(
            """
            SELECT l.ref_code, l.created_at, l.name, l.phone, l.email, l.intent,
                   l.property_type, l.preferred_area, l.budget, l.floor_level,
                   l.source, l.status, l.assigned_to, li.title AS listing_title,
                   l.message, l.notes
            FROM leads l
            LEFT JOIN listings li ON li.id = l.listing_id
            ORDER BY l.created_at DESC, l.id DESC
            """
        ).fetchall()
        buf = io.StringIO()
        writer = csv.writer(buf)
        headers = [
            "Ref Code", "Created At", "Name", "Phone", "Email", "Intent",
            "Property Type", "Preferred Area", "Budget", "Floor Level",
            "Source", "Status", "Assigned To", "Listing", "Message", "Notes",
        ]
        writer.writerow(headers)
        for r in rows:
            writer.writerow([csv_safe(r[k]) for k in r.keys()])
        resp = Response(buf.getvalue(), mimetype="text/csv; charset=utf-8")
        resp.headers["Content-Disposition"] = 'attachment; filename="tanisha-leads.csv"'
        return resp

    @app.route("/api/admin/visits", methods=["GET"])
    @require_admin(check_csrf=False)
    def api_admin_list_visits():
        db = get_db()
        rows = db.execute(
            """
            SELECT v.*, li.title AS listing_title, li.slug AS listing_slug, l.ref_code AS lead_ref
            FROM site_visits v
            LEFT JOIN listings li ON li.id = v.listing_id
            LEFT JOIN leads l ON l.id = v.lead_id
            ORDER BY v.preferred_date DESC, v.id DESC
            """
        ).fetchall()
        return jsonify({"items": [dict(r) for r in rows]})

    @app.route("/api/admin/visits/<int:visit_id>", methods=["PATCH", "PUT"])
    @require_admin()
    def api_admin_update_visit(visit_id: int):
        db = get_db()
        existing = db.execute("SELECT * FROM site_visits WHERE id = ?", (visit_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Site visit not found."}), 404
        data = request.get_json(silent=True) or {}
        status = str(data.get("status", existing["status"])).strip().lower()
        if status not in VALID_VISIT_STATUSES:
            return jsonify({"error": "Invalid visit status."}), 400
        notes = str(data.get("notes", existing["notes"])).strip()[:800]
        db.execute(
            "UPDATE site_visits SET status = ?, notes = ?, updated_at = ? WHERE id = ?",
            (status, notes, utc_now_iso(), visit_id),
        )
        db.commit()
        row = db.execute(
            """
            SELECT v.*, li.title AS listing_title, li.slug AS listing_slug, l.ref_code AS lead_ref
            FROM site_visits v
            LEFT JOIN listings li ON li.id = v.listing_id
            LEFT JOIN leads l ON l.id = v.lead_id
            WHERE v.id = ?
            """,
            (visit_id,),
        ).fetchone()
        return jsonify(dict(row))

    @app.route("/api/admin/visits/<int:visit_id>", methods=["DELETE"])
    @require_admin()
    def api_admin_delete_visit(visit_id: int):
        db = get_db()
        cur = db.execute("DELETE FROM site_visits WHERE id = ?", (visit_id,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Site visit not found."}), 404
        return jsonify({"ok": True})

    @app.route("/api/admin/reviews", methods=["GET"])
    @require_admin(check_csrf=False)
    def api_admin_list_reviews():
        rows = get_db().execute("SELECT * FROM reviews ORDER BY verified ASC, id DESC").fetchall()
        return jsonify({"items": [dict(r) for r in rows]})

    @app.route("/api/admin/reviews/<int:review_id>", methods=["PATCH", "PUT"])
    @require_admin()
    def api_admin_update_review(review_id: int):
        db = get_db()
        existing = db.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
        if not existing:
            return jsonify({"error": "Review not found."}), 404
        data = request.get_json(silent=True) or {}
        verified = 1 if data.get("verified", bool(existing["verified"])) else 0
        db.execute("UPDATE reviews SET verified = ? WHERE id = ?", (verified, review_id))
        db.commit()
        row = db.execute("SELECT * FROM reviews WHERE id = ?", (review_id,)).fetchone()
        return jsonify(dict(row))

    @app.route("/api/admin/reviews/<int:review_id>", methods=["DELETE"])
    @require_admin()
    def api_admin_delete_review(review_id: int):
        db = get_db()
        cur = db.execute("DELETE FROM reviews WHERE id = ?", (review_id,))
        db.commit()
        if cur.rowcount == 0:
            return jsonify({"error": "Review not found."}), 404
        return jsonify({"ok": True})

    @app.route("/api/admin/settings", methods=["GET"])
    @require_admin(check_csrf=False)
    def api_admin_get_settings():
        return jsonify({"settings": load_settings()})

    @app.route("/api/admin/settings", methods=["PUT", "PATCH"])
    @require_admin()
    def api_admin_update_settings():
        data = request.get_json(silent=True) or {}
        allowed = {
            "brand_name", "tagline", "phone_primary", "phone_primary_raw",
            "phone_alt", "phone_alt_raw", "email", "instagram_handle",
            "instagram_url", "hours", "stat_rating", "stat_reviews",
            "stat_years", "stat_hours", "office_1_tag", "office_1_name",
            "office_1_address", "office_1_maps", "office_2_tag",
            "office_2_name", "office_2_address", "office_2_maps",
        }
        db = get_db()
        for k, v in data.items():
            if k in allowed:
                db.execute(
                    "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, str(v).strip()[:300]),
                )
        db.commit()
        return jsonify({"settings": load_settings(), "message": "Settings saved."})

    return app


app = create_app()

if __name__ == "__main__":
    host = os.environ.get("HOST", "127.0.0.1")
    port = int(os.environ.get("PORT", "5050"))
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    print(f"Tanisha Real Estate running at http://{host}:{port}")
    print(f"Admin CRM available at       http://{host}:{port}/admin")
    app.run(host=host, port=port, debug=debug)
