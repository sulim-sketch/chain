"""Pydantic v2 schemas for the sample item API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ItemBase(BaseModel):
    """Fields shared by item create/update/read payloads."""

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class ItemCreate(ItemBase):
    """Request schema for creating an item."""


class ItemUpdate(BaseModel):
    """Request schema for partially updating an item."""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)


class ItemRead(ItemBase):
    """Response schema returned to the frontend."""

    id: int
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)
