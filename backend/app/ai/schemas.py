from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CharacterOut(BaseModel):
    id: str
    name: str
    category: str
    description: str
    avatar_ref: str = Field(serialization_alias="avatarRef")


class MessageOut(BaseModel):
    id: UUID
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime = Field(serialization_alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ConversationOut(BaseModel):
    id: UUID
    character_id: str = Field(serialization_alias="characterId")
    messages: list[MessageOut] = Field(default_factory=list)
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")
    memory_enabled: bool = Field(serialization_alias="memoryEnabled")
    summary: str
    affinity: int
    last_affinity_day: date | None = Field(default=None, serialization_alias="lastAffinityDay")

    model_config = ConfigDict(populate_by_name=True)


class CreateConversationIn(BaseModel):
    character_id: str = Field(min_length=1, max_length=32)


class SendMessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)

    @field_validator("content")
    @classmethod
    def normalize_content(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("content must not be empty")
        return value
