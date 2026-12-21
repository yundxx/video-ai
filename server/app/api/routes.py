from __future__ import annotations

from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import delete, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..adapters.registry import available_execution_adapters, available_storage_adapters
from ..architecture import CORE_PROJECTS, LAYERS, STAGES, TABLE_NAMES
from ..config import get_settings
from ..db import get_db
from ..models import Project, Task, TaskLog, Workflow
from ..schemas import (
    ArchitectureProject,
    ArchitectureResponse,
    ArchitectureStage,
    CancelResponse,
    HealthResponse,
    IntegrationRead,
    ProjectCreate,
    ProjectRead,
    ProjectUpdate,
    RunResponse,
    TaskCreate,
    TaskRead,
    WorkflowCreate,
    WorkflowRead,
    WorkflowUpdate,
)
from ..services.task_runner import TaskRunner

router = APIRouter()
settings = get_settings()
runner = TaskRunner(settings)


def project_or_404(db: Session, project_id: str) -> Project:
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="project not found")
    return project


def workflow_or_404(db: Session, workflow_id: str) -> Workflow:
    workflow = db.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    return workflow


def task_or_404(db: Session, task_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="task not found")
    return task


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health(db: Session = Depends(get_db)) -> HealthResponse:
    database = "ok"
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        database = "degraded"
    return HealthResponse(
        status="ok" if database == "ok" else "degraded",
        service=settings.app_name,
        environment=settings.environment,
        database=database,
        execution_backend=settings.execution_backend,
        object_storage_backend=settings.object_storage_backend,
    )


@router.get("/architecture", response_model=ArchitectureResponse, tags=["system"])
def architecture() -> ArchitectureResponse:
    return ArchitectureResponse(
        core_projects=[ArchitectureProject(**item) for item in CORE_PROJECTS],
        layers=LAYERS,
        stages=[ArchitectureStage(**item) for item in STAGES],
        table_names=TABLE_NAMES,
    )


@router.get("/integrations", response_model=IntegrationRead, tags=["system"])
def integrations() -> IntegrationRead:
    return IntegrationRead(
        execution_backend=settings.execution_backend,
        execution_adapters=available_execution_adapters(),
        object_storage_backend=settings.object_storage_backend,
        object_storage_adapters=available_storage_adapters(),
        event_bus_adapters=["memory", "redis"],
    )


@router.post("/projects", response_model=ProjectRead, status_code=status.HTTP_201_CREATED, tags=["projects"])
def create_project(payload: ProjectCreate, db: Session = Depends(get_db)) -> Project:
    project = Project(**payload.model_dump())
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="project name already exists")
    db.refresh(project)
    return project


@router.get("/projects", response_model=List[ProjectRead], tags=["projects"])
def list_projects(db: Session = Depends(get_db)) -> List[Project]:
    return list(db.scalars(select(Project).order_by(Project.created_at.desc())))


@router.get("/projects/{project_id}", response_model=ProjectRead, tags=["projects"])
def get_project(project_id: str, db: Session = Depends(get_db)) -> Project:
    return project_or_404(db, project_id)


@router.put("/projects/{project_id}", response_model=ProjectRead, tags=["projects"])
@router.patch("/projects/{project_id}", response_model=ProjectRead, tags=["projects"])
def update_project(project_id: str, payload: ProjectUpdate, db: Session = Depends(get_db)) -> Project:
    project = project_or_404(db, project_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(project, key, value)
    db.add(project)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="project name already exists")
    db.refresh(project)
    return project


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["projects"])
def delete_project(project_id: str, db: Session = Depends(get_db)) -> None:
    project = project_or_404(db, project_id)
    workflow_ids = list(db.scalars(select(Workflow.id).where(Workflow.project_id == project_id)))
    if workflow_ids:
        task_ids = list(db.scalars(select(Task.id).where(Task.workflow_id.in_(workflow_ids))))
        if task_ids:
            db.execute(delete(TaskLog).where(TaskLog.task_id.in_(task_ids)))
            db.execute(delete(Task).where(Task.id.in_(task_ids)))
        db.execute(delete(Workflow).where(Workflow.id.in_(workflow_ids)))
    db.delete(project)
    db.commit()


@router.post("/projects/{project_id}/workflows", response_model=WorkflowRead, status_code=status.HTTP_201_CREATED, tags=["workflows"])
def create_workflow(project_id: str, payload: WorkflowCreate, db: Session = Depends(get_db)) -> Workflow:
    project_or_404(db, project_id)
    workflow = Workflow(project_id=project_id, **payload.model_dump())
    db.add(workflow)
    db.commit()
    db.refresh(workflow)
    return workflow


@router.get("/projects/{project_id}/workflows", response_model=List[WorkflowRead], tags=["workflows"])
def list_project_workflows(project_id: str, db: Session = Depends(get_db)) -> List[Workflow]:
    project_or_404(db, project_id)
    return list(db.scalars(select(Workflow).where(Workflow.project_id == project_id).order_by(Workflow.created_at.desc())))


@router.get("/workflows/{workflow_id}", response_model=WorkflowRead, tags=["workflows"])
def get_workflow(workflow_id: str, db: Session = Depends(get_db)) -> Workflow:
    return workflow_or_404(db, workflow_id)


@router.put("/workflows/{workflow_id}", response_model=WorkflowRead, tags=["workflows"])
@router.patch("/workflows/{workflow_id}", response_model=WorkflowRead, tags=["workflows"])
def update_workflow(workflow_id: str, payload: WorkflowUpdate, db: Session = Depends(get_db)) -> Workflow:
    workflow = workflow_or_404(db, workflow_id)
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(workflow, key, value)
    db.add(workflow)
    db.commit()
    db.refresh(workflow)
    return workflow


@router.delete("/workflows/{workflow_id}", status_code=status.HTTP_204_NO_CONTENT, tags=["workflows"])
def delete_workflow(workflow_id: str, db: Session = Depends(get_db)) -> None:
    workflow = workflow_or_404(db, workflow_id)
    task_ids = list(db.scalars(select(Task.id).where(Task.workflow_id == workflow_id)))
    if task_ids:
        db.execute(delete(TaskLog).where(TaskLog.task_id.in_(task_ids)))
        db.execute(delete(Task).where(Task.id.in_(task_ids)))
    db.delete(workflow)
    db.commit()


@router.post("/workflows/{workflow_id}/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED, tags=["tasks"])
def create_task(workflow_id: str, payload: TaskCreate, db: Session = Depends(get_db)) -> Task:
    workflow_or_404(db, workflow_id)
    values = payload.model_dump()
    values["timeout_seconds"] = values["timeout_seconds"] or settings.default_timeout_seconds
    values["adapter"] = values["adapter"] or settings.execution_backend
    task = Task(workflow_id=workflow_id, **values)
    db.add(task)
    db.commit()
    db.refresh(task)
    return task


@router.get("/workflows/{workflow_id}/tasks", response_model=List[TaskRead], tags=["tasks"])
def list_workflow_tasks(workflow_id: str, db: Session = Depends(get_db)) -> List[Task]:
    workflow_or_404(db, workflow_id)
    return list(db.scalars(select(Task).where(Task.workflow_id == workflow_id).order_by(Task.created_at.desc())))


@router.get("/tasks/{task_id}", response_model=TaskRead, tags=["tasks"])
def get_task(task_id: str, db: Session = Depends(get_db)) -> Task:
    return task_or_404(db, task_id)


@router.post("/tasks/{task_id}/run", response_model=RunResponse, tags=["tasks"])
def run_task(task_id: str, db: Session = Depends(get_db)) -> RunResponse:
    task = task_or_404(db, task_id)
    try:
        task, execution_id, retryable = runner.run(db, task)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    return RunResponse(task=task, execution_id=execution_id, retryable=retryable)


@router.post("/tasks/{task_id}/cancel", response_model=CancelResponse, tags=["tasks"])
def cancel_task(task_id: str, db: Session = Depends(get_db)) -> CancelResponse:
    task = task_or_404(db, task_id)
    return CancelResponse(task=runner.cancel(db, task), cancelled=True)
