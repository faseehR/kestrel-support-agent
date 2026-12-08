"""Synthetic demo data for the fictional store "Kestrel Outdoor Co." (Lahore, Pakistan).

EVERYTHING HERE IS FAKE. No real customers, orders or contact details.

Run manually:  python -m app.seed            (seed only if empty)
               python -m app.seed --reset    (drop all tables, recreate, reseed)
"""
import argparse
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import Base, SessionLocal, engine, utcnow
from app.models import Inventory, Order, OrderItem, Product, User
from app.security import hash_password

# Demo credentials are intentionally public — this is a portfolio demo.
DEMO_ACCOUNTS = [
    {"email": "ayesha@demo.kestrel.pk", "password": "Demo@1234", "full_name": "Ayesha Khan", "role": "customer"},
    {"email": "bilal@demo.kestrel.pk", "password": "Demo@1234", "full_name": "Bilal Ahmed", "role": "customer"},
    {"email": "admin@demo.kestrel.pk", "password": "Admin@1234", "full_name": "Store Admin", "role": "admin"},
]

PRODUCTS = [
    # sku, name, category, price (PKR), stock, description
    ("TNT-TL2", "TrailLite 2 Tent", "Tents", 38500, 14,
     "Two-person, three-season backpacking tent. 1.9 kg packed, 3000 mm waterproof flysheet, two doors."),
    ("TNT-SP4", "Summit Pro 4 Tent", "Tents", 72000, 0,
     "Four-person, four-season expedition tent for snow and high wind. 4.8 kg, 5000 mm flysheet."),
    ("BPK-R45", "Ridgeline 45L Backpack", "Backpacks", 21500, 22,
     "45-litre trekking pack with adjustable back system, rain cover and hydration sleeve."),
    ("BPK-D22", "Daypack 22L", "Backpacks", 8900, 40,
     "Lightweight 22-litre daypack with padded laptop sleeve and water-resistant fabric."),
    ("JKT-NDN", "Nanga Down Jacket", "Clothing", 29900, 3,
     "700-fill-power down jacket rated for -10 °C, packs into its own pocket."),
    ("JKT-SSR", "StormShell Rain Jacket", "Clothing", 16500, 18,
     "Breathable 2.5-layer waterproof shell with taped seams and adjustable hood."),
    ("SLP-G05", "Glacier -5 °C Sleeping Bag", "Sleeping", 18700, 9,
     "Mummy-shaped synthetic sleeping bag, comfort rating -5 °C, compression sack included."),
    ("CKG-BCS", "Basecamp Camp Stove", "Cooking", 7400, 25,
     "Compact screw-on gas stove, 3000 W output, boils 1 litre of water in about 4 minutes."),
    ("WTR-HFF", "HydroFlow Water Filter", "Water", 6200, 31,
     "Hollow-fibre squeeze filter, 0.1 micron, filters up to 1000 litres."),
    ("ACC-TCP", "Trekker Carbon Trekking Poles", "Accessories", 11800, 12,
     "Pair of carbon-fibre, three-section poles with cork grips, 230 g per pole."),
    ("ACC-AH4", "Alpine Headlamp 400", "Accessories", 4900, 0,
     "400-lumen USB-C rechargeable headlamp with red night mode, IPX6 water resistance."),
]

# order_number, customer email, status, days ago, city, [(sku, qty)]
ORDERS = [
    ("ORD-1001", "ayesha@demo.kestrel.pk", "delivered", 18, "Lahore", [("BPK-D22", 1), ("WTR-HFF", 1)]),
    ("ORD-1002", "ayesha@demo.kestrel.pk", "processing", 1, "Lahore", [("TNT-TL2", 1), ("SLP-G05", 2)]),
    ("ORD-1003", "ayesha@demo.kestrel.pk", "shipped", 3, "Islamabad", [("JKT-SSR", 1)]),
    ("ORD-1004", "bilal@demo.kestrel.pk", "pending", 0, "Karachi", [("BPK-R45", 1), ("ACC-TCP", 1)]),
    ("ORD-1005", "bilal@demo.kestrel.pk", "cancelled", 9, "Karachi", [("CKG-BCS", 2)]),
    ("ORD-1006", "bilal@demo.kestrel.pk", "delivered", 30, "Multan", [("JKT-NDN", 1)]),
]


def seed(db: Session) -> bool:
    """Insert demo data if the users table is empty. Returns True if data was inserted."""
    if db.scalar(select(User.id).limit(1)) is not None:
        return False

    users: dict[str, User] = {}
    for account in DEMO_ACCOUNTS:
        user = User(
            email=account["email"],
            full_name=account["full_name"],
            role=account["role"],
            password_hash=hash_password(account["password"]),
        )
        db.add(user)
        users[user.email] = user

    products: dict[str, Product] = {}
    for sku, name, category, price, stock, description in PRODUCTS:
        product = Product(sku=sku, name=name, category=category, price=Decimal(price), description=description)
        product.inventory = Inventory(quantity=stock)
        db.add(product)
        products[sku] = product
    db.flush()

    now = utcnow()
    for number, email, status, days_ago, city, lines in ORDERS:
        created = now - timedelta(days=days_ago, hours=2)
        order = Order(
            order_number=number,
            customer=users[email],
            status=status,
            shipping_city=city,
            created_at=created,
            updated_at=created,
            total=Decimal(0),
        )
        total = Decimal(0)
        for sku, qty in lines:
            product = products[sku]
            order.items.append(OrderItem(product=product, quantity=qty, unit_price=product.price))
            total += product.price * qty
        order.total = total
        if status in ("shipped", "delivered"):
            order.tracking_number = f"TCS-{number[-4:]}88{days_ago:02d}"
        if status in ("pending", "processing", "shipped"):
            order.estimated_delivery = now + timedelta(days=4 if status != "shipped" else 2)
        if status == "cancelled":
            order.cancelled_at = created + timedelta(hours=3)
        db.add(order)

    db.commit()
    return True


def reset_and_seed() -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        seed(db)


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed synthetic demo data")
    parser.add_argument("--reset", action="store_true", help="drop and recreate all tables first")
    args = parser.parse_args()
    if args.reset:
        reset_and_seed()
        print("Database reset and seeded with synthetic demo data.")
        return
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        print("Seeded." if seed(db) else "Data already present; nothing to do.")


if __name__ == "__main__":
    main()
