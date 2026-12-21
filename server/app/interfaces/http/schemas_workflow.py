from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class WorkflowDefinitionCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    definition: Dict[str, Any]
    publish: bool = False


class WorkflowRunCreateRequest(BaseModel):
    title: str = Field(min_length=1, max_length=160)
    definition_id: Optional[str] = None
    input_json: Dict[str, Any] = Field(default_factory=dict)


class WorkflowDefinitionUpdateRequest(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=120)
    definition: Dict[str, Any]


class ReviewDecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]
    reason: str = Field(default="", max_length=4000)
    artifact_id: Optional[str] = None


class PublishPlanCreateRequest(BaseModel):
    run_id: str
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(default="", max_length=5000)
    platform: Literal["dry_run", "douyin_dry_run", "xiaohongshu_dry_run", "bilibili_dry_run"] = "dry_run"
    scheduled_at: Optional[str] = None


class PublishPlanUpdateRequest(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=5000)
    platform: Optional[Literal["dry_run", "douyin_dry_run", "xiaohongshu_dry_run", "bilibili_dry_run"]] = None
    scheduled_at: Optional[str] = None


class PublishConfirmRequest(BaseModel):
    simulate: Literal["succeeded", "failed", "unknown"] = "succeeded"


class ArtifactExportRequest(BaseModel):
    formats: List[Literal["gif", "webp", "wav", "mp3"]] = Field(min_length=1, max_length=4)


class ArtifactVariantSpec(BaseModel):
    label: str = Field(default="variant", max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    width: int = Field(ge=16, le=1920)
    height: int = Field(ge=16, le=1920)
    fps: Literal[24, 25, 30, 60] = 30


class ArtifactVariantsRequest(BaseModel):
    variants: List[ArtifactVariantSpec] = Field(min_length=1, max_length=4)
