"""Pydantic models for request/response validation (FastAPI rejects invalid input with HTTP 422)."""
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=8, max_length=128)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None, max_length=36)

    @field_validator("message")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Message cannot be empty")
        return value


class ChatResponse(BaseModel):
    conversation_id: str
    reply: str
    intent: str
    sources: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    suggestions: list[str] = []
    trace: list[str] = []


class CancelRequest(BaseModel):
    confirmation_token: str = Field(min_length=10, max_length=200)


class TicketCreate(BaseModel):
    issue: str = Field(min_length=5, max_length=4000)
    contact_email: EmailStr | None = None


class TicketStatusUpdate(BaseModel):
    status: Literal["open", "in_progress", "resolved", "closed"]


class InventoryUpdate(BaseModel):
    quantity: int = Field(ge=0, le=100000)


class ProductUpdate(BaseModel):
    price: float | None = Field(default=None, ge=0, le=10_000_000)
    is_active: bool | None = None
