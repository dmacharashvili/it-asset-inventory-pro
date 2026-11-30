"""Small helper for paginated list responses."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def paginate(db: Session, query, page: int, page_size: int, schema) -> dict:
    """Run `query` with LIMIT/OFFSET and return {items, total, page, page_size}."""
    total = db.scalar(select(func.count()).select_from(query.order_by(None).subquery()))
    rows = db.scalars(query.offset((page - 1) * page_size).limit(page_size)).all()
    return {
        "items": [schema.model_validate(r) for r in rows],
        "total": total or 0,
        "page": page,
        "page_size": page_size,
    }
