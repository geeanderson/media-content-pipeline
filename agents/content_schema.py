from __future__ import annotations

from typing import List

from pydantic import BaseModel, Field, ConfigDict, field_validator


class LLMOutput(BaseModel):
    model_config = ConfigDict(extra="allow")

    hook: str = ""
    caption: str = ""
    cta: str = ""
    hashtags: List[str] = Field(default_factory=list)
    on_screen_text: List[str] = Field(default_factory=list)
    video_script: List[str] = Field(default_factory=list)

    @field_validator("hashtags", mode="before")
    @classmethod
    def _coerce_hashtags(cls, v):
        if v is None:
            return []
        if isinstance(v, str):
            return [p for p in v.split() if p]
        if isinstance(v, list):
            return [str(x) for x in v]
        return []

    @field_validator("on_screen_text", "video_script", mode="before")
    @classmethod
    def _coerce_list(cls, v):
        if v is None:
            return []
        if isinstance(v, list):
            return [str(x) for x in v]
        if isinstance(v, str):
            return [v]
        return []
