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
    custom_description: str | None = Field(default=None, serialization_alias="customDescription")
    personality: str | None = None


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


class MemoryActionIn(BaseModel):
    action: Literal["toggle", "clear", "reset"]


class MemoryOut(BaseModel):
    id: UUID
    character_id: str | None = Field(default=None, serialization_alias="characterId")
    conversation_id: UUID | None = Field(default=None, serialization_alias="conversationId")
    memory_type: str = Field(serialization_alias="type")
    content: str
    importance: int
    created_at: datetime = Field(serialization_alias="createdAt")
    updated_at: datetime = Field(serialization_alias="updatedAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class MemoryUpdateIn(BaseModel):
    content: str = Field(min_length=1, max_length=1000)
    importance: int = Field(default=3, ge=1, le=5)


class CharacterCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    category: str = Field(min_length=1, max_length=32)
    description: str = Field(min_length=1, max_length=2000)
    personality: str = Field(min_length=1, max_length=4000)
    background: str = Field(default="", max_length=4000)
    initial_greeting: str = Field(default="", max_length=1000)
    avatar_ref: str = Field(default="default", min_length=1, max_length=120)
    visibility: Literal["private", "unlisted", "public"] = "private"


class CharacterUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    category: str | None = Field(default=None, min_length=1, max_length=32)
    description: str | None = Field(default=None, min_length=1, max_length=2000)
    personality: str | None = Field(default=None, min_length=1, max_length=4000)
    background: str | None = Field(default=None, max_length=4000)
    initial_greeting: str | None = Field(default=None, max_length=1000)
    avatar_ref: str | None = Field(default=None, min_length=1, max_length=120)
    visibility: Literal["private", "unlisted", "public"] | None = None


class ReportCreateIn(BaseModel):
    character_id: str = Field(min_length=1, max_length=32)
    reason: str = Field(min_length=1, max_length=1000)

    @field_validator("reason")
    @classmethod
    def normalize_reason(cls, value: str) -> str:
        value = " ".join(value.split()).strip()
        if not value:
            raise ValueError("reason must not be empty")
        return value


class ReportOut(BaseModel):
    id: UUID
    character_id: str = Field(serialization_alias="characterId")
    reason: str
    status: Literal["pending", "reviewed", "dismissed"]
    created_at: datetime = Field(serialization_alias="createdAt")

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class ReportDecisionIn(BaseModel):
    status: Literal["reviewed", "dismissed"]
    note: str | None = Field(default=None, max_length=1000)


class CharacterDecisionIn(BaseModel):
    status: Literal["published", "rejected", "suspended", "archived"]
    note: str | None = Field(default=None, max_length=1000)


class CharacterManageOut(BaseModel):
    id: str
    name: str
    category: str
    description: str
    personality: str
    background: str
    initial_greeting: str
    avatar_ref: str = Field(serialization_alias="avatarRef")
    visibility: str
    workflow_status: str = Field(serialization_alias="workflowStatus")
    published: bool

    model_config = ConfigDict(from_attributes=True, populate_by_name=True)


class AdminCharacterOut(BaseModel):
    id: str
    name: str
    category: str
    custom_description: str | None = Field(default=None, serialization_alias="customDescription")
    personality: str | None = None
    persona_version: str = Field(serialization_alias="personaVersion")
    published: bool
    updated_at: datetime = Field(serialization_alias="updatedAt")

    model_config = ConfigDict(populate_by_name=True)


class AdminCharacterUpdateIn(BaseModel):
    """Only the fields sent are changed; an empty text restores the original one."""

    name: str | None = Field(default=None, max_length=80)
    category: Literal["tech", "creative", "productivity", "story"] | None = None
    description: str | None = Field(default=None, max_length=2000)
    personality: str | None = Field(default=None, max_length=4000)

    model_config = ConfigDict(extra="forbid")


class AdminWebhookOut(BaseModel):
    id: UUID
    reference: str
    event_type: str = Field(serialization_alias="eventType")
    status: str
    retry_count: int = Field(serialization_alias="retryCount")
    error_code: str | None = Field(default=None, serialization_alias="errorCode")
    created_at: datetime = Field(serialization_alias="createdAt")


class AdminBlockedRequestOut(BaseModel):
    id: UUID
    character_id: str = Field(serialization_alias="characterId")
    error_code: str = Field(serialization_alias="errorCode")
    refunded: bool
    created_at: datetime = Field(serialization_alias="createdAt")


class AdminAuditOut(BaseModel):
    id: UUID
    action: str
    entity_type: str = Field(serialization_alias="entityType")
    entity_id: str | None = Field(default=None, serialization_alias="entityId")
    created_at: datetime = Field(serialization_alias="createdAt")


class AdminEventsOut(BaseModel):
    webhooks: list[AdminWebhookOut]
    blocked_requests: list[AdminBlockedRequestOut] = Field(serialization_alias="blockedRequests")
    audit: list[AdminAuditOut]
