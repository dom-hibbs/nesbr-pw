from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class AttributeMatch(BaseModel):
    attribute: str = Field(min_length=1, max_length=100)
    value: str = Field(min_length=1, max_length=500)
    match_type: Literal["exact", "contains"] = "exact"


class WatchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: str
    check_interval_seconds: int = Field(default=30, ge=5, le=3600)
    match_tag: Optional[str] = None
    match_attributes: list[AttributeMatch] = Field(min_length=1)
    match_expect: Literal["present", "absent", "enabled"] = "present"
    desired_quantity: int = Field(default=1, ge=1, le=99)

    @field_validator("url")
    @classmethod
    def url_must_be_http(cls, v: str) -> str:
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("match_tag")
    @classmethod
    def normalize_tag(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip().lower()
        return v or None


class WatchUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    url: Optional[str] = None
    check_interval_seconds: Optional[int] = Field(default=None, ge=5, le=3600)
    match_tag: Optional[str] = None
    match_attributes: Optional[list[AttributeMatch]] = Field(default=None, min_length=1)
    match_expect: Optional[Literal["present", "absent", "enabled"]] = None
    desired_quantity: Optional[int] = Field(default=None, ge=1, le=99)
    status: Optional[Literal["active", "paused"]] = None


class TestCheckRequest(BaseModel):
    url: str
    match_tag: Optional[str] = None
    match_attributes: list[AttributeMatch] = Field(min_length=1)
    match_expect: Literal["present", "absent", "enabled"] = "present"


class SettingsUpdate(BaseModel):
    discord_webhook_url: Optional[str] = None
