"""Product + inventory lookups. These are the *only* product functions the agent can call.

The agent passes a short search string; we never let it write SQL. Search terms are escaped and
used with parameterised ILIKE filters, so input like `%' OR 1=1 --` is just a harmless string.
"""
import re
from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.models import Product

LOW_STOCK_THRESHOLD = 5
_STOP = {
    "the", "a", "an", "is", "are", "do", "you", "have", "any", "in", "stock", "available", "availability",
    "price", "cost", "how", "much", "what", "show", "me", "your", "for", "of", "and", "or", "it", "there",
    "can", "i", "buy", "get", "does", "sell", "please", "tell", "about", "products", "product", "item",
    "items", "currently", "still", "left", "many", "check", "to", "with", "on", "my", "we", "this", "that",
    "kestrel", "need", "want", "looking", "some", "need", "rs", "pkr", "now", "today",
}


def extract_search_terms(query: str, max_terms: int = 6) -> list[str]:
    words = re.findall(r"[a-z0-9]+", query.lower())
    terms: list[str] = []
    for word in words:
        if word in _STOP or len(word) < 2:
            continue
        if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]  # "tents" -> "tent"
        if word not in terms:
            terms.append(word)
    return terms[:max_terms]


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def stock_status(quantity: int) -> str:
    if quantity <= 0:
        return "out_of_stock"
    if quantity <= LOW_STOCK_THRESHOLD:
        return "low_stock"
    return "in_stock"


def product_to_dict(product: Product) -> dict[str, Any]:
    quantity = product.inventory.quantity if product.inventory else 0
    return {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "category": product.category,
        "description": product.description,
        "price": float(product.price),
        "currency": product.currency,
        "is_active": product.is_active,
        "stock_quantity": quantity,
        "stock_status": stock_status(quantity),
    }


def search_products(db: Session, query: str, limit: int = 5) -> list[Product]:
    """Rank active products by how many search terms hit the name (x3), category (x2), description (x1)."""
    limit = max(1, min(limit, 20))
    terms = extract_search_terms(query)
    if not terms:
        return []
    conditions = []
    for term in terms:
        pattern = f"%{_escape_like(term)}%"
        conditions += [
            Product.name.ilike(pattern, escape="\\"),
            Product.category.ilike(pattern, escape="\\"),
            Product.description.ilike(pattern, escape="\\"),
            Product.sku.ilike(pattern, escape="\\"),
        ]
    candidates = db.scalars(
        select(Product).options(joinedload(Product.inventory)).where(Product.is_active.is_(True), or_(*conditions))
    ).unique().all()

    def score(product: Product) -> int:
        name, category, description = product.name.lower(), product.category.lower(), product.description.lower()
        total = 0
        for term in terms:
            total += 3 * (term in name) + 2 * (term in category) + 1 * (term in description) + 3 * (term in product.sku.lower())
        return total

    ranked = sorted(candidates, key=lambda p: (-score(p), p.name))
    if ranked:
        best = score(ranked[0])
        # Keep only strong matches: "TrailLite tent" should not also list every other tent.
        ranked = [p for p in ranked if score(p) >= max(1, best * 0.75)]
    return ranked[:limit]


def get_product(db: Session, product_id: int) -> Product | None:
    return db.scalar(
        select(Product).options(joinedload(Product.inventory)).where(Product.id == product_id, Product.is_active.is_(True))
    )


def list_products(db: Session, include_inactive: bool = False) -> list[Product]:
    stmt = select(Product).options(joinedload(Product.inventory)).order_by(Product.category, Product.name)
    if not include_inactive:
        stmt = stmt.where(Product.is_active.is_(True))
    return list(db.scalars(stmt).unique().all())
