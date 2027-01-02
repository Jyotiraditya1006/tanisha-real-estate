"""SQLite database layer, schema, helpers, and Kharghar seed data."""

from __future__ import annotations

import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
IS_VERCEL = bool(os.environ.get("VERCEL"))
DEFAULT_DB_PATH = "/tmp/tanisha.db" if IS_VERCEL else os.path.join(BASE_DIR, "instance", "tanisha.db")


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def format_inr(amount: Optional[int], purpose: str = "buy") -> str:
    """Format an integer INR amount cleanly for Indian real estate."""
    if amount is None or amount <= 0:
        return "Price on Request"
    if purpose == "rent":
        s = str(int(amount))
        if len(s) > 3:
            last3 = s[-3:]
            rest = s[:-3]
            groups = []
            while len(rest) > 2:
                groups.insert(0, rest[-2:])
                rest = rest[:-2]
            if rest:
                groups.insert(0, rest)
            formatted = ",".join(groups) + "," + last3
        else:
            formatted = s
        return f"₹{formatted} / mo"
    if amount >= 10_000_000:
        cr = amount / 10_000_000
        text = f"{cr:.2f}".rstrip("0").rstrip(".")
        return f"₹{text} Cr"
    if amount >= 100_000:
        lakhs = amount / 100_000
        text = f"{lakhs:.2f}".rstrip("0").rstrip(".")
        return f"₹{text} Lakh"
    return f"₹{amount:,}"


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s-]", "", text)
    text = re.sub(r"[\s_-]+", "-", text)
    return text.strip("-") or "property"


def floor_category_for_level(level: int) -> str:
    if level >= 25:
        return "penthouse"
    if level >= 17:
        return "sky"
    if level >= 8:
        return "hill"
    return "garden"


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    path = db_path or os.environ.get("DB_PATH") or DEFAULT_DB_PATH
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    conn = sqlite3.connect(path, timeout=15.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin' CHECK (role IN ('admin', 'agent')),
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT NOT NULL UNIQUE,
    user_id INTEGER NOT NULL,
    csrf_token TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS listings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    slug TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    purpose TEXT NOT NULL CHECK (purpose IN ('buy', 'rent')),
    property_type TEXT NOT NULL,
    floor_category TEXT NOT NULL CHECK (floor_category IN ('garden', 'hill', 'sky', 'penthouse')),
    floor_level INTEGER NOT NULL DEFAULT 10,
    total_floors INTEGER NOT NULL DEFAULT 28,
    sector TEXT NOT NULL,
    society_name TEXT NOT NULL DEFAULT '',
    price INTEGER NOT NULL,
    price_display TEXT NOT NULL,
    deposit INTEGER DEFAULT 0,
    area_sqft INTEGER NOT NULL,
    bedrooms INTEGER NOT NULL DEFAULT 2,
    bathrooms INTEGER NOT NULL DEFAULT 2,
    parking TEXT NOT NULL DEFAULT '1 Covered',
    furnishing TEXT NOT NULL DEFAULT 'Semi-Furnished',
    possession TEXT NOT NULL DEFAULT 'Ready to Move',
    facing TEXT NOT NULL DEFAULT 'East',
    rera_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'available' CHECK (status IN ('available', 'reserved', 'sold', 'rented')),
    featured INTEGER NOT NULL DEFAULT 0,
    description TEXT NOT NULL DEFAULT '',
    highlights_json TEXT NOT NULL DEFAULT '[]',
    amenities_json TEXT NOT NULL DEFAULT '[]',
    images_json TEXT NOT NULL DEFAULT '[]',
    view_count INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_purpose ON listings(purpose);
CREATE INDEX IF NOT EXISTS idx_listings_status ON listings(status);
CREATE INDEX IF NOT EXISTS idx_listings_floor_cat ON listings(floor_category);
CREATE INDEX IF NOT EXISTS idx_listings_sector ON listings(sector);
CREATE INDEX IF NOT EXISTS idx_listings_price ON listings(price);

CREATE TABLE IF NOT EXISTS leads (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref_code TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    intent TEXT NOT NULL CHECK (intent IN ('buy', 'sell', 'rent')),
    property_type TEXT NOT NULL DEFAULT '',
    preferred_area TEXT NOT NULL DEFAULT '',
    budget TEXT NOT NULL DEFAULT '',
    message TEXT NOT NULL DEFAULT '',
    listing_id INTEGER,
    floor_level INTEGER,
    source TEXT NOT NULL DEFAULT 'enquiry_form',
    status TEXT NOT NULL DEFAULT 'new'
        CHECK (status IN ('new', 'contacted', 'visit_scheduled', 'negotiating', 'closed_won', 'closed_lost')),
    notes TEXT NOT NULL DEFAULT '',
    assigned_to TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (listing_id) REFERENCES listings (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_leads_status ON leads(status);
CREATE INDEX IF NOT EXISTS idx_leads_intent ON leads(intent);
CREATE INDEX IF NOT EXISTS idx_leads_created ON leads(created_at DESC);

CREATE TABLE IF NOT EXISTS site_visits (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id INTEGER,
    listing_id INTEGER,
    name TEXT NOT NULL,
    phone TEXT NOT NULL,
    email TEXT NOT NULL DEFAULT '',
    preferred_date TEXT NOT NULL,
    preferred_time TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'confirmed', 'completed', 'cancelled')),
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (lead_id) REFERENCES leads (id) ON DELETE SET NULL,
    FOREIGN KEY (listing_id) REFERENCES listings (id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_visits_date ON site_visits(preferred_date);
CREATE INDEX IF NOT EXISTS idx_visits_status ON site_visits(status);

CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    author_name TEXT NOT NULL,
    role_or_sector TEXT NOT NULL DEFAULT '',
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    quote TEXT NOT NULL,
    verified INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS floor_tiers (
    key TEXT PRIMARY KEY,
    label TEXT NOT NULL,
    range_label TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL,
    min_level INTEGER NOT NULL,
    max_level INTEGER NOT NULL,
    rep_level INTEGER NOT NULL,
    specs_json TEXT NOT NULL,
    image_url TEXT NOT NULL,
    image_alt TEXT NOT NULL,
    wa_message TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


DEFAULT_SETTINGS: Dict[str, str] = {
    "brand_name": "Tanisha Real Estate",
    "tagline": "Kharghar · Navi Mumbai",
    "phone_primary": "+91 93206 65999",
    "phone_primary_raw": "919320665999",
    "phone_alt": "+91 93239 47715",
    "phone_alt_raw": "919323947715",
    "email": "hello@tanisharealestate.in",
    "instagram_handle": "@tanisha.realestate",
    "instagram_url": "https://www.instagram.com/tanisha.realestate",
    "hours": "Open daily, 9:00 AM – 10:00 PM",
    "stat_rating": "4.9★",
    "stat_reviews": "475+",
    "stat_years": "19 yrs",
    "stat_hours": "9–10",
    "office_1_tag": "Office · Sector 6",
    "office_1_name": "Shah Arcade",
    "office_1_address": "Shop No. 34, Shah Arcade, Near Regency Garden, Sector 6, Kharghar, Navi Mumbai — 410210",
    "office_1_maps": "https://maps.app.goo.gl/xyd2ZDa4HGyAqErY8?g_st=ic",
    "office_2_tag": "Office · Sector 20",
    "office_2_name": "Jalvayu",
    "office_2_address": "Jalvayu, Sector 20, Kharghar, Navi Mumbai — 410210",
    "office_2_maps": "https://maps.app.goo.gl/xyd2ZDa4HGyAqErY8?g_st=ic",
}

DEFAULT_FLOOR_TIERS: List[Dict[str, Any]] = [
    {
        "key": "penthouse",
        "label": "Penthouse",
        "range_label": "Top Floors · Terrace Homes",
        "title": "The Penthouse Level",
        "description": (
            "The crown of the building — private terraces, double-height light and sunsets "
            "that belong to you alone. For hosts, dreamers and anyone who wants Kharghar spread out below."
        ),
        "min_level": 25,
        "max_level": 28,
        "rep_level": 27,
        "specs": [
            ["Typical homes", "Penthouse / terrace residences"],
            ["Views", "Skyline & hill panorama"],
            ["Best for", "Entertaining, privacy, prestige"],
        ],
        "image_url": "/static/images/penthouse-terrace.webp",
        "image_alt": "Penthouse terrace at dusk with skyline view",
        "wa_message": "Hi Tanisha Real Estate, I'm interested in penthouse / terrace homes in Kharghar. Please share what's available.",
        "sort_order": 1,
    },
    {
        "key": "sky",
        "label": "Sky Residences",
        "range_label": "Upper Floors · Sky Residences",
        "title": "The Sky Residences",
        "description": (
            "High above the traffic, where the breeze is cooler and the windows frame the whole city. "
            "Spacious family layouts with the best light in the building."
        ),
        "min_level": 17,
        "max_level": 24,
        "rep_level": 21,
        "specs": [
            ["Typical homes", "3 BHK & larger family homes"],
            ["Views", "City lights & open sky"],
            ["Best for", "Families wanting space + view"],
        ],
        "image_url": "/static/images/living-room.jpg",
        "image_alt": "High-rise living room with sunset city views",
        "wa_message": "Hi Tanisha Real Estate, I'm interested in upper-floor sky residences in Kharghar. Please share what's available.",
        "sort_order": 2,
    },
    {
        "key": "hill",
        "label": "Hill View",
        "range_label": "Mid Floors · Hill View",
        "title": "The Hill-View Floors",
        "description": (
            "Kharghar's signature — green hills outside your bedroom window and monsoon clouds rolling past. "
            "The sweet spot of view, value and everyday ease."
        ),
        "min_level": 8,
        "max_level": 16,
        "rep_level": 12,
        "specs": [
            ["Typical homes", "2 & 3 BHK homes"],
            ["Views", "Kharghar hills & greenery"],
            ["Best for", "Calm mornings, balanced budgets"],
        ],
        "image_url": "/static/images/master-bedroom.jpg",
        "image_alt": "Bedroom with warm panelling and evening views",
        "wa_message": "Hi Tanisha Real Estate, I'm interested in hill-view homes in Kharghar. Please share what's available.",
        "sort_order": 3,
    },
    {
        "key": "garden",
        "label": "Garden Level",
        "range_label": "Lower Floors · Garden Level",
        "title": "The Garden Level",
        "description": (
            "Step out into green. Lower floors near podium gardens and amenities — easy access for "
            "elders, kids and pets, with the society's life right at your door."
        ),
        "min_level": 2,
        "max_level": 7,
        "rep_level": 4,
        "specs": [
            ["Typical homes", "1 & 2 BHK homes"],
            ["Views", "Podium gardens & amenities"],
            ["Best for", "Easy access, first homes, rentals"],
        ],
        "image_url": "/static/images/kitchen.jpg",
        "image_alt": "Bright kitchen opening towards greenery",
        "wa_message": "Hi Tanisha Real Estate, I'm interested in lower / garden-level homes in Kharghar. Please share what's available.",
        "sort_order": 4,
    },
]

SEED_LISTINGS: List[Dict[str, Any]] = [
    {
        "title": "Skyline Crown 4 BHK Terrace Penthouse",
        "purpose": "buy",
        "property_type": "Penthouse",
        "floor_category": "penthouse",
        "floor_level": 27,
        "total_floors": 28,
        "sector": "Sector 6",
        "society_name": "Regency Heights",
        "price": 34500000,
        "deposit": 0,
        "area_sqft": 2650,
        "bedrooms": 4,
        "bathrooms": 4,
        "parking": "2 Covered",
        "furnishing": "Semi-Furnished",
        "possession": "Ready to Move",
        "facing": "East-West Cross",
        "rera_id": "P52000028412",
        "status": "available",
        "featured": 1,
        "description": (
            "A rare top-floor penthouse near Regency Garden with a wrap-around private deck overlooking "
            "Kharghar hills and the city skyline. Double-height living room, Italian marble flooring, "
            "modular kitchen and direct elevator foyer."
        ),
        "highlights": [
            "600 sq ft private sunset terrace deck",
            "Double-height living & dining pavilion",
            "Uninterrupted 270° Kharghar hill views",
            "2 side-by-side covered podium parking bays",
        ],
        "amenities": ["Infinity Pool", "Clubhouse", "Sky Lounge", "Gymnasium", "24x7 Security", "EV Charging"],
        "images": [
            "/static/images/penthouse-terrace.webp",
            "/static/images/living-room.jpg",
            "/static/images/master-bedroom.jpg",
            "/static/images/kitchen.jpg",
        ],
    },
    {
        "title": "Golden Hour 3 BHK Sky Residence",
        "purpose": "buy",
        "property_type": "3 BHK",
        "floor_category": "sky",
        "floor_level": 21,
        "total_floors": 28,
        "sector": "Sector 12",
        "society_name": "Aurelia Towers",
        "price": 19500000,
        "deposit": 0,
        "area_sqft": 1680,
        "bedrooms": 3,
        "bathrooms": 3,
        "parking": "2 Covered",
        "furnishing": "Semi-Furnished",
        "possession": "Ready to Move",
        "facing": "East",
        "rera_id": "P52000031084",
        "status": "available",
        "featured": 1,
        "description": (
            "Sun-drenched upper-floor 3 BHK residence overlooking Central Park greens and the Kharghar "
            "golf horizon. Floor-to-ceiling sliding glass in every bedroom, dedicated utility balcony "
            "and whisper-quiet cross-ventilation."
        ),
        "highlights": [
            "Corner unit with 3-side open breeze",
            "5 min walk to Kharghar Metro Station",
            "Separate servant washroom & dry balcony",
            "Modular kitchen with chimney & hob included",
        ],
        "amenities": ["Swimming Pool", "Gymnasium", "Jogging Track", "Children's Play Area", "Power Backup"],
        "images": [
            "/static/images/living-room.jpg",
            "/static/images/master-bedroom.jpg",
            "/static/images/kitchen.jpg",
            "/static/images/penthouse-terrace.webp",
        ],
    },
    {
        "title": "Serene Hills 3 BHK Corner Suite",
        "purpose": "buy",
        "property_type": "3 BHK",
        "floor_category": "hill",
        "floor_level": 14,
        "total_floors": 24,
        "sector": "Sector 20",
        "society_name": "Jalvayu Enclave",
        "price": 16800000,
        "deposit": 0,
        "area_sqft": 1520,
        "bedrooms": 3,
        "bathrooms": 3,
        "parking": "1 Covered",
        "furnishing": "Semi-Furnished",
        "possession": "Ready to Move",
        "facing": "North-East",
        "rera_id": "P52000019205",
        "status": "available",
        "featured": 1,
        "description": (
            "Calm, well-maintained 3 BHK family home in sought-after Sector 20 facing the lush "
            "Pandavkada hill range. Walking distance to reputed schools, daily markets and our "
            "Jalvayu office."
        ),
        "highlights": [
            "Direct green hill view from master suite",
            "Vaastu-compliant North-East main entrance",
            "Society has active clubhouse & senior corner",
            "Close to Apeejay & Ryan International Schools",
        ],
        "amenities": ["Clubhouse", "Landscaped Garden", "CCTV Security", "Intercom", "Visitor Parking"],
        "images": [
            "/static/images/master-bedroom.jpg",
            "/static/images/living-room.jpg",
            "/static/images/kitchen.jpg",
            "/static/images/kharghar-hills.jpg",
        ],
    },
    {
        "title": "Regency Parkside 2 BHK Family Home",
        "purpose": "buy",
        "property_type": "2 BHK",
        "floor_category": "hill",
        "floor_level": 11,
        "total_floors": 22,
        "sector": "Sector 6",
        "society_name": "Shah Signature",
        "price": 12200000,
        "deposit": 0,
        "area_sqft": 1140,
        "bedrooms": 2,
        "bathrooms": 2,
        "parking": "1 Covered",
        "furnishing": "Unfurnished",
        "possession": "Ready to Move",
        "facing": "East",
        "rera_id": "P52000024991",
        "status": "available",
        "featured": 1,
        "description": (
            "Practical, zero-wastage 2 BHK layout right near Regency Garden and Shah Arcade. "
            "Ideal for young families seeking quick highway access, strong resale value and a "
            "vibrant neighbourhood."
        ),
        "highlights": [
            "2 mins from Sion-Panvel Highway",
            "Generous living room with wide balcony",
            "Clear OC & society conveyance complete",
            "Zero brokerage consultation on first visit",
        ],
        "amenities": ["Gymnasium", "Indoor Games", "Children's Play Area", "24x7 Water Supply", "Lift Backup"],
        "images": [
            "/static/images/living-room.jpg",
            "/static/images/kitchen.jpg",
            "/static/images/master-bedroom.jpg",
        ],
    },
    {
        "title": "Monsoon Greens 2 BHK Garden Level",
        "purpose": "buy",
        "property_type": "2 BHK",
        "floor_category": "garden",
        "floor_level": 4,
        "total_floors": 18,
        "sector": "Sector 15",
        "society_name": "Emerald Courtyard",
        "price": 9800000,
        "deposit": 0,
        "area_sqft": 995,
        "bedrooms": 2,
        "bathrooms": 2,
        "parking": "1 Open",
        "furnishing": "Semi-Furnished",
        "possession": "Ready to Move",
        "facing": "North",
        "rera_id": "P52000017532",
        "status": "available",
        "featured": 0,
        "description": (
            "Bright podium-facing 2 BHK home with serene tree-top views and effortless access for "
            "elders and children. Quiet internal lane in Sector 15 with strong rental yield."
        ),
        "highlights": [
            "Directly overlooking podium lawn & walking path",
            "Elder-friendly low-floor convenience",
            "Freshly painted & ready for immediate handover",
            "Near D-Mart & daily essentials",
        ],
        "amenities": ["Podium Garden", "Security Gate", "Rainwater Harvesting", "Children's Play Area"],
        "images": [
            "/static/images/kitchen.jpg",
            "/static/images/living-room.jpg",
            "/static/images/kharghar-hills.jpg",
        ],
    },
    {
        "title": "Central Vista 2 BHK Furnished Rental",
        "purpose": "rent",
        "property_type": "2 BHK",
        "floor_category": "sky",
        "floor_level": 18,
        "total_floors": 26,
        "sector": "Sector 10",
        "society_name": "Crestview Residency",
        "price": 38000,
        "deposit": 125000,
        "area_sqft": 1080,
        "bedrooms": 2,
        "bathrooms": 2,
        "parking": "1 Covered",
        "furnishing": "Furnished",
        "possession": "Immediate",
        "facing": "West",
        "rera_id": "",
        "status": "available",
        "featured": 1,
        "description": (
            "Move-in-ready furnished 2 BHK on the 18th floor with sunset views, split ACs, smart TV, "
            "wardrobes, queen beds, refrigerator and washing machine. Personally verified by our team."
        ),
        "highlights": [
            "Complete modular kitchen & appliances",
            "High-speed fiber broadband pre-wired",
            "Corporate & family tenants welcome",
            "Quick registered leave & license agreement",
        ],
        "amenities": ["Swimming Pool", "Gymnasium", "24x7 Security", "Covered Parking", "Power Backup"],
        "images": [
            "/static/images/kitchen.jpg",
            "/static/images/master-bedroom.jpg",
            "/static/images/living-room.jpg",
        ],
    },
    {
        "title": "Pandavkada Ridge 3 BHK Rental",
        "purpose": "rent",
        "property_type": "3 BHK",
        "floor_category": "hill",
        "floor_level": 13,
        "total_floors": 24,
        "sector": "Sector 21",
        "society_name": "Valley Symphony",
        "price": 52000,
        "deposit": 175000,
        "area_sqft": 1490,
        "bedrooms": 3,
        "bathrooms": 3,
        "parking": "1 Covered",
        "furnishing": "Semi-Furnished",
        "possession": "Immediate",
        "facing": "East",
        "rera_id": "",
        "status": "available",
        "featured": 0,
        "description": (
            "Spacious hill-facing 3 BHK ideal for families relocating to Navi Mumbai. Includes modular "
            "kitchen, wardrobes in all bedrooms, fans, geysers and safety grilles."
        ),
        "highlights": [
            "Unobstructed hill view & monsoon breeze",
            "Dedicated home-office alcove in living room",
            "Pets allowed with society guidelines",
            "10 mins to Kharghar Railway Station",
        ],
        "amenities": ["Clubhouse", "Gymnasium", "Garden", "CCTV Security", "Intercom"],
        "images": [
            "/static/images/master-bedroom.jpg",
            "/static/images/kharghar-hills.jpg",
            "/static/images/kitchen.jpg",
        ],
    },
    {
        "title": "Golf View Compact 1 BHK Starter Home",
        "purpose": "buy",
        "property_type": "1 BHK",
        "floor_category": "garden",
        "floor_level": 6,
        "total_floors": 16,
        "sector": "Sector 35G",
        "society_name": "Horizon Nest",
        "price": 6200000,
        "deposit": 0,
        "area_sqft": 645,
        "bedrooms": 1,
        "bathrooms": 2,
        "parking": "1 Open",
        "furnishing": "Unfurnished",
        "possession": "Ready to Move",
        "facing": "East",
        "rera_id": "P52000040218",
        "status": "available",
        "featured": 0,
        "description": (
            "Smart first home or high-demand investment property in rapidly appreciating Sector 35G "
            "near Central Park and the upcoming Metro corridor. Low maintenance, crisp floor plan."
        ),
        "highlights": [
            "High rental demand from IT & banking professionals",
            "Dual-bathroom rare 1 BHK configuration",
            "Loan-approved with leading PSU & private banks",
            "Near Utsav Chowk Metro access",
        ],
        "amenities": ["Security", "Elevator", "Garden Seating", "CCTV", "Solar Hot Water"],
        "images": [
            "/static/images/living-room.jpg",
            "/static/images/kitchen.jpg",
            "/static/images/kharghar-hills.jpg",
        ],
    },
    {
        "title": "Terrace Duplex 3 BHK Sky Villa",
        "purpose": "buy",
        "property_type": "Penthouse",
        "floor_category": "penthouse",
        "floor_level": 26,
        "total_floors": 27,
        "sector": "Sector 7",
        "society_name": "Belvedere Heights",
        "price": 28500000,
        "deposit": 0,
        "area_sqft": 2240,
        "bedrooms": 3,
        "bathrooms": 4,
        "parking": "2 Covered",
        "furnishing": "Furnished",
        "possession": "Ready to Move",
        "facing": "North-West",
        "rera_id": "P52000033819",
        "status": "reserved",
        "featured": 0,
        "description": (
            "Architectural duplex sky villa with floating wooden staircase, designer kitchen island "
            "and a landscaped private terrace curated for evening gatherings above Kharghar."
        ),
        "highlights": [
            "Fully furnished by award-winning interior studio",
            "Private landscaped pergola terrace",
            "Smart lighting & automated curtains",
            "Boutique tower with only 2 flats per floor",
        ],
        "amenities": ["Private Terrace", "Concierge", "Rooftop Lounge", "Gymnasium", "Valet Parking"],
        "images": [
            "/static/images/penthouse-terrace.webp",
            "/static/images/master-bedroom.jpg",
            "/static/images/kitchen.jpg",
        ],
    },
    {
        "title": "Metro Walk 1 BHK Cozy Rental",
        "purpose": "rent",
        "property_type": "1 BHK",
        "floor_category": "garden",
        "floor_level": 3,
        "total_floors": 14,
        "sector": "Sector 12",
        "society_name": "Parkside Residency",
        "price": 22000,
        "deposit": 70000,
        "area_sqft": 610,
        "bedrooms": 1,
        "bathrooms": 1,
        "parking": "Two-Wheeler",
        "furnishing": "Semi-Furnished",
        "possession": "Immediate",
        "facing": "South-East",
        "rera_id": "",
        "status": "available",
        "featured": 0,
        "description": (
            "Clean, bright 1 BHK apartment 4 minutes from Kharghar Metro and local markets. "
            "Great option for working professionals or couples seeking a calm, safe society."
        ),
        "highlights": [
            "Kitchen cabinets, wardrobe & geyser fitted",
            "Zero water shortage, gated society",
            "Direct landlord coordination",
            "Flexible move-in date",
        ],
        "amenities": ["CCTV Security", "24x7 Water", "Lift", "Garden Area"],
        "images": [
            "/static/images/kitchen.jpg",
            "/static/images/living-room.jpg",
        ],
    },
]

SEED_REVIEWS: List[Dict[str, Any]] = [
    {
        "author_name": "Rohan & Meera Deshmukh",
        "role_or_sector": "Bought 3 BHK · Sector 20",
        "rating": 5,
        "quote": (
            "Tanisha Real Estate showed us only properties that genuinely matched our budget and "
            "hill-view preference. Zero pushiness, crystal-clear paperwork, and they stood with us "
            "right until registration day."
        ),
        "verified": 1,
    },
    {
        "author_name": "Vikram Kulkarni",
        "role_or_sector": "Rented 2 BHK · Sector 10",
        "rating": 5,
        "quote": (
            "Relocated from Pune with a tight deadline. In one afternoon their team took us through "
            "five verified flats, handled the agreement seamlessly, and we moved in within the week."
        ),
        "verified": 1,
    },
    {
        "author_name": "Ananya Nair",
        "role_or_sector": "Sold 2 BHK · Sector 6",
        "rating": 5,
        "quote": (
            "They gave us an honest local valuation instead of inflating numbers just to win the "
            "mandate. Found serious buyers within 3 weeks and closed cleanly at a price we loved."
        ),
        "verified": 1,
    },
    {
        "author_name": "Siddharth & Pooja Joshi",
        "role_or_sector": "Bought 2 BHK · Sector 15",
        "rating": 5,
        "quote": (
            "As first-time buyers we had a hundred questions about societies, OC, and loans. The "
            "Shah Arcade team patiently explained every detail like family."
        ),
        "verified": 1,
    },
    {
        "author_name": "Farhan Shaikh",
        "role_or_sector": "Landlord · Sector 12",
        "rating": 5,
        "quote": (
            "Been working with Tanisha Real Estate for over six years for my rental apartment. "
            "Reliable tenants, prompt renewals, and always reachable on WhatsApp."
        ),
        "verified": 1,
    },
    {
        "author_name": "Neha & Amit Gokhale",
        "role_or_sector": "Bought Penthouse · Sector 6",
        "rating": 5,
        "quote": (
            "From comparing floor views to finalising the terrace unit near Regency Garden, "
            "the team handled every negotiation and bank coordination effortlessly."
        ),
        "verified": 1,
    },
]

SEED_LEADS: List[Dict[str, Any]] = [
    {
        "ref_code": "TRE-2026-0001",
        "name": "Aditi Patil",
        "phone": "+91 98201 44512",
        "email": "aditi.patil@example.com",
        "intent": "buy",
        "property_type": "3 BHK",
        "preferred_area": "Sector 20, Jalvayu",
        "budget": "₹1.7 Cr",
        "message": "Looking for a hill-facing 3 BHK on mid/high floor, ready to move.",
        "source": "enquiry_form",
        "status": "visit_scheduled",
        "notes": "Interested in Serene Hills 3 BHK; Sunday morning visit confirmed.",
        "assigned_to": "Tanisha Team",
    },
    {
        "ref_code": "TRE-2026-0002",
        "name": "Karan Mehta",
        "phone": "+91 98195 77820",
        "email": "karan.mehta@example.com",
        "intent": "rent",
        "property_type": "2 BHK",
        "preferred_area": "Sector 10 or 12",
        "budget": "₹35k–40k / mo",
        "message": "Need furnished 2 BHK near Metro for family of 3.",
        "source": "floor_explorer",
        "status": "contacted",
        "notes": "Shared Central Vista 2 BHK video on WhatsApp.",
        "assigned_to": "Tanisha Team",
    },
    {
        "ref_code": "TRE-2026-0003",
        "name": "Priya Menon",
        "phone": "+91 99670 33108",
        "email": "",
        "intent": "sell",
        "property_type": "2 BHK",
        "preferred_area": "Sector 6",
        "budget": "₹1.25 Cr expected",
        "message": "Planning to sell my 2 BHK near Regency Garden in next 2 months.",
        "source": "enquiry_form",
        "status": "new",
        "notes": "",
        "assigned_to": "",
    },
]


def init_db(db_path: Optional[str] = None) -> None:
    """Create schema and idempotently seed initial data if empty."""
    conn = get_connection(db_path)
    try:
        conn.executescript(SCHEMA_SQL)
        now = utc_now_iso()

        # Settings
        for key, value in DEFAULT_SETTINGS.items():
            conn.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                (key, value),
            )

        # Floor tiers
        for tier in DEFAULT_FLOOR_TIERS:
            conn.execute(
                """
                INSERT OR IGNORE INTO floor_tiers
                    (key, label, range_label, title, description, min_level, max_level,
                     rep_level, specs_json, image_url, image_alt, wa_message, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    tier["key"],
                    tier["label"],
                    tier["range_label"],
                    tier["title"],
                    tier["description"],
                    tier["min_level"],
                    tier["max_level"],
                    tier["rep_level"],
                    json.dumps(tier["specs"]),
                    tier["image_url"],
                    tier["image_alt"],
                    tier["wa_message"],
                    tier["sort_order"],
                ),
            )

        # Listings
        listing_count = conn.execute("SELECT COUNT(*) FROM listings").fetchone()[0]
        if listing_count == 0:
            for item in SEED_LISTINGS:
                slug = slugify(f"{item['title']}-{item['sector']}")
                conn.execute(
                    """
                    INSERT INTO listings
                        (slug, title, purpose, property_type, floor_category, floor_level,
                         total_floors, sector, society_name, price, price_display, deposit,
                         area_sqft, bedrooms, bathrooms, parking, furnishing, possession,
                         facing, rera_id, status, featured, description, highlights_json,
                         amenities_json, images_json, view_count, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        slug,
                        item["title"],
                        item["purpose"],
                        item["property_type"],
                        item["floor_category"],
                        item["floor_level"],
                        item["total_floors"],
                        item["sector"],
                        item["society_name"],
                        item["price"],
                        format_inr(item["price"], item["purpose"]),
                        item.get("deposit", 0),
                        item["area_sqft"],
                        item["bedrooms"],
                        item["bathrooms"],
                        item["parking"],
                        item["furnishing"],
                        item["possession"],
                        item["facing"],
                        item["rera_id"],
                        item["status"],
                        item["featured"],
                        item["description"],
                        json.dumps(item["highlights"]),
                        json.dumps(item["amenities"]),
                        json.dumps(item["images"]),
                        0,
                        now,
                        now,
                    ),
                )

        # Reviews
        review_count = conn.execute("SELECT COUNT(*) FROM reviews").fetchone()[0]
        if review_count == 0:
            for r in SEED_REVIEWS:
                conn.execute(
                    """
                    INSERT INTO reviews (author_name, role_or_sector, rating, quote, verified, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (r["author_name"], r["role_or_sector"], r["rating"], r["quote"], r["verified"], now),
                )

        # Seed sample leads only on fresh DB
        lead_count = conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        if lead_count == 0:
            for ld in SEED_LEADS:
                conn.execute(
                    """
                    INSERT INTO leads
                        (ref_code, name, phone, email, intent, property_type, preferred_area,
                         budget, message, source, status, notes, assigned_to, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        ld["ref_code"],
                        ld["name"],
                        ld["phone"],
                        ld["email"],
                        ld["intent"],
                        ld["property_type"],
                        ld["preferred_area"],
                        ld["budget"],
                        ld["message"],
                        ld["source"],
                        ld["status"],
                        ld["notes"],
                        ld["assigned_to"],
                        now,
                        now,
                    ),
                )

        # Seed initial admin user if no users exist
        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if user_count == 0:
            admin_name = os.environ.get("ADMIN_NAME", "Tanisha Admin").strip()
            admin_email = os.environ.get("ADMIN_EMAIL", "admin@tanisharealestate.in").strip().lower()
            admin_password = os.environ.get("ADMIN_PASSWORD", "Tanisha@2026")
            conn.execute(
                """
                INSERT INTO users (name, email, password_hash, role, created_at)
                VALUES (?, ?, ?, 'admin', ?)
                """,
                (admin_name, admin_email, generate_password_hash(admin_password, method="pbkdf2:sha256:600000"), now),
            )

        conn.commit()
    finally:
        conn.close()


def serialize_listing(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["featured"] = bool(d.get("featured"))
    d["highlights"] = json.loads(d.pop("highlights_json", "[]") or "[]")
    d["amenities"] = json.loads(d.pop("amenities_json", "[]") or "[]")
    d["images"] = json.loads(d.pop("images_json", "[]") or "[]")
    if not d["images"]:
        d["images"] = ["/static/images/living-room.jpg"]
    d["cover_image"] = d["images"][0]
    if d.get("purpose") == "buy" and d.get("area_sqft"):
        d["price_per_sqft"] = round(d["price"] / d["area_sqft"])
    else:
        d["price_per_sqft"] = None
    return d


def serialize_floor_tier(row: sqlite3.Row) -> Dict[str, Any]:
    d = dict(row)
    d["specs"] = json.loads(d.pop("specs_json", "[]") or "[]")
    return d


def next_lead_ref_code(conn: sqlite3.Connection) -> str:
    year = datetime.now(timezone.utc).year
    row = conn.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM leads").fetchone()
    seq = int(row["max_id"]) + 1
    while True:
        code = f"TRE-{year}-{seq:04d}"
        exists = conn.execute("SELECT 1 FROM leads WHERE ref_code = ?", (code,)).fetchone()
        if not exists:
            return code
        seq += 1


def csv_safe(val: Any) -> str:
    """Escape formula-injection prefixes when exporting CSV."""
    s = "" if val is None else str(val)
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s
