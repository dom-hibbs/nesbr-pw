from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class WatchCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    url: str
    monitor_mode: Literal["http", "browser"] = "http"
    check_interval_seconds: int = Field(default=30, ge=5, le=3600)
    detection_mode: Literal["auto", "selector"] = "auto"
    selector: Optional[str] = None
    selector_expect: Optional[Literal["present", "absent", "enabled"]] = None
    desired_quantity: int = Field(default=1, ge=1, le=99)

    @field_validator("url")
    @classmethod
    def url_must_be_http(cls, v: str) -> str:
        if not (v.startswith("http://") or v.startswith("https://")):
            raise ValueError("URL must start with http:// or https://")
        return v

    @field_validator("selector")
    @classmethod
    def selector_required_for_selector_mode(cls, v, info):
        if info.data.get("detection_mode") == "selector" and not v:
            raise ValueError("A CSS selector is required when detection mode is 'selector'")
        return v


class WatchUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    url: Optional[str] = None
    monitor_mode: Optional[Literal["http", "browser"]] = None
    check_interval_seconds: Optional[int] = Field(default=None, ge=5, le=3600)
    detection_mode: Optional[Literal["auto", "selector"]] = None
    selector: Optional[str] = None
    selector_expect: Optional[Literal["present", "absent", "enabled"]] = None
    desired_quantity: Optional[int] = Field(default=None, ge=1, le=99)
    status: Optional[Literal["active", "paused"]] = None


class TestCheckRequest(BaseModel):
    url: str
    monitor_mode: Literal["http", "browser"] = "http"
    detection_mode: Literal["auto", "selector"] = "auto"
    selector: Optional[str] = None
    selector_expect: Optional[Literal["present", "absent", "enabled"]] = None


class SettingsUpdate(BaseModel):
    discord_webhook_url: Optional[str] = None
