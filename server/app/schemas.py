from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    service: str
    environment: str
    database: str
    execution_backend: str
    object_storage_backend: str


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    owner_id: Optional[str] = None


class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    owner_id: Optional[str] = None
    status: Optional[str] = None


class ProjectRead(ProjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    created_at: datetime
    updated_at: datetime


class WorkflowCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str = ""
    stage_code: Optional[str] = Field(default=None, pattern=r"^N(?:0[1-9]|1[0-9])$")
    config: Dict[str, Any] = Field(default_factory=dict)


class WorkflowUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = None
    stage_code: Optional[str] = Field(default=None, pattern=r"^N(?:0[1-9]|1[0-9])$")
    config: Optional[Dict[str, Any]] = None
    status: Optional[str] = None


class WorkflowRead(WorkflowCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    project_id: str
    status: str
    created_at: datetime
    updated_at: datetime


class TaskCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    task_type: str = "generic"
    adapter: Optional[str] = None
    input_payload: Dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: Optional[int] = Field(default=None, ge=1, le=86400)


class TaskRead(TaskCreate):
    model_config = ConfigDict(from_attributes=True)
    id: str
    workflow_id: str
    status: str
    output_payload: Dict[str, Any]
    error_message: Optional[str]
    attempts: int
    created_at: datetime
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    updated_at: datetime


class RunResponse(BaseModel):
    task: TaskRead
    execution_id: str
    retryable: bool = False


class CancelResponse(BaseModel):
    task: TaskRead
    cancelled: bool


class IntegrationRead(BaseModel):
    execution_backend: str
    execution_adapters: List[str]
    object_storage_backend: str
    object_storage_adapters: List[str]
    event_bus_adapters: List[str]


class ArchitectureProject(BaseModel):
    key: str
    display_name: str
    layer: str
    role: str


class ArchitectureStage(BaseModel):
    code: str
    name: str
    layer: str


class ArchitectureResponse(BaseModel):
    core_projects: List[ArchitectureProject]
    layers: List[str]
    stages: List[ArchitectureStage]
    table_names: List[str]
