"""Database operations for the sample item resource."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Item
from app.schemas import ItemCreate, ItemUpdate


def list_items(db: Session) -> list[Item]:
    """Return all items ordered by most recent first."""

    return list(db.scalars(select(Item).order_by(Item.created_at.desc())))


def get_item(db: Session, item_id: int) -> Item | None:
    """Return one item by primary key."""

    return db.get(Item, item_id)


def create_item(db: Session, item_in: ItemCreate) -> Item:
    """Create and persist one item."""

    item = Item(**item_in.model_dump())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update_item(db: Session, item: Item, item_in: ItemUpdate) -> Item:
    """Apply partial updates to an existing item."""

    for field, value in item_in.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def delete_item(db: Session, item: Item) -> None:
    """Delete one item."""

    db.delete(item)
    db.commit()
