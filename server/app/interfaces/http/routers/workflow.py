from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query
from starlette.responses import FileResponse

from app.contexts.workflow_orchestration.adapters.service import workflow_service
from app.contexts.workflow_orchestration.adapters.publish_service import publish_service
from app.contexts.workflow_orchestration.adapters.export_service import export_service
from app.interfaces.http.deps import get_principal
from app.interfaces.http.schemas_workflow import (
    ArtifactExportRequest, ArtifactVariantsRequest, PublishConfirmRequest, PublishPlanCreateRequest, PublishPlanUpdateRequest,
    ReviewDecisionRequest, WorkflowDefinitionCreateRequest, WorkflowDefinitionUpdateRequest, WorkflowRunCreateRequest,
)
from app.shared_kernel.principal import AuthContext

router = APIRouter(prefix="/workflow", tags=["workflow"])


@router.get("/capabilities")
def workflow_capabilities() -> dict:
    return {"execution": "postgres_lease_outbox_worker", "stages": 19, "paid_cloud_calls": False,
            "publish_mode": "deterministic_dry_run", "local_ai_status": "model_dependent", "ffmpeg": "available"}


@router.get("/definitions")
def list_definitions(principal: AuthContext = Depends(get_principal)) -> list:
    return workflow_service.list_definitions(principal)


@router.post("/definitions", status_code=201)
def create_definition(payload: WorkflowDefinitionCreateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.create_definition(principal, payload.name, payload.definition, payload.publish)


@router.get("/definitions/{definition_id}")
def get_definition(definition_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.get_definition(principal, definition_id)


@router.post("/definitions/{definition_id}/publish")
def publish_definition(definition_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.publish_definition(principal, definition_id)


@router.patch("/definitions/{definition_id}")
def update_definition(definition_id: str, payload: WorkflowDefinitionUpdateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.update_definition(principal, definition_id, payload.definition, payload.name)


@router.post("/projects/{project_id}/videos/{video_id}/runs", status_code=201)
def create_run(project_id: str, video_id: str, payload: WorkflowRunCreateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.create_run(principal, project_id, video_id, title=payload.title,
                                       input_json=payload.input_json, definition_id=payload.definition_id)


@router.get("/runs")
def list_runs(video_id: Optional[str] = Query(default=None), limit: int = Query(default=20, ge=1, le=100),
              offset: int = Query(default=0, ge=0), principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.list_runs(principal, limit, offset, video_id)


@router.get("/runs/{run_id}")
def get_run(run_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.get_run(principal, run_id)


@router.post("/runs/{run_id}/cancel")
def cancel_run(run_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.cancel_run(principal, run_id)


@router.get("/reviews/pending")
def pending_reviews(principal: AuthContext = Depends(get_principal)) -> list:
    return workflow_service.list_pending_reviews(principal)


@router.post("/reviews/{task_id}/decision")
def decide_review(task_id: str, payload: ReviewDecisionRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return workflow_service.review(principal, task_id, payload.decision, payload.reason, payload.artifact_id)


@router.get("/artifacts/{artifact_id}/content")
def artifact_content(artifact_id: str, principal: AuthContext = Depends(get_principal)):
    path, media_type, filename = workflow_service.artifact_content(principal, artifact_id)
    return FileResponse(path, media_type=media_type, filename=filename, content_disposition_type="inline")


@router.post("/artifacts/{artifact_id}/exports", status_code=201)
def export_artifact(artifact_id: str, payload: ArtifactExportRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return export_service.export(principal, artifact_id, list(payload.formats))


@router.post("/artifacts/{artifact_id}/variants", status_code=201)
def export_artifact_variants(artifact_id: str, payload: ArtifactVariantsRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return export_service.export_variants(principal, artifact_id, [item.model_dump() for item in payload.variants])


@router.get("/publish/plans")
def list_publish_plans(limit: int = Query(default=20, ge=1, le=100), offset: int = Query(default=0, ge=0),
                       principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.list_plans(principal, limit, offset)


@router.post("/publish/plans", status_code=201)
def create_publish_plan(payload: PublishPlanCreateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.create_plan(principal, run_id=payload.run_id, title=payload.title,
        description=payload.description, platform=payload.platform, scheduled_at=payload.scheduled_at)


@router.get("/publish/plans/{plan_id}")
def get_publish_plan(plan_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.get_plan(principal, plan_id)


@router.patch("/publish/plans/{plan_id}")
def update_publish_plan(plan_id: str, payload: PublishPlanUpdateRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.update_plan(principal, plan_id, payload.model_dump(exclude_unset=True))


@router.post("/publish/plans/{plan_id}/package")
def create_publish_package(plan_id: str, principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.create_package(principal, plan_id)


@router.post("/publish/plans/{plan_id}/confirm")
def confirm_publish_plan(plan_id: str, payload: PublishConfirmRequest, principal: AuthContext = Depends(get_principal)) -> dict:
    return publish_service.confirm(principal, plan_id, payload.simulate)
