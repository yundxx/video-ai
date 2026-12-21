"""Imports every context-owned SQLAlchemy model for metadata and Alembic."""

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, JSON, String
from sqlalchemy.orm import Mapped, mapped_column

from app.contexts.ai_capability_cost.adapters.models import (  # noqa: F401
    BudgetHoldModel,
    CostLedgerEntryModel,
    PriceRateModel,
    VideoBudgetModel,
)
from app.contexts.workspace_assets.adapters.persistence.models import (  # noqa: F401
    InvitationModel,
    MembershipModel,
    RefreshTokenModel,
    TenantModel,
    UserModel,
)
from app.contexts.workspace_assets.adapters.persistence.workspace_models import (  # noqa: F401
    WorkspaceAssetModel,
    WorkspaceAssetVersionModel,
    WorkspaceProjectModel,
    WorkspaceVideoModel,
    VideoSourceModel,
)
from app.contexts.rights_governance.adapters.models import (  # noqa: F401
    AuthorizationGrantEventModel,
    AuthorizationGrantModel,
)
from app.contexts.workflow_orchestration.adapters.persistence.models import (  # noqa: F401
    PublishPackageModel,
    PublishPlanModel,
    PublishReceiptModel,
    ReviewDecisionModel,
    StageAttemptModel,
    StageTaskModel,
    WorkflowArtifactModel,
    WorkflowDefinitionModel,
    WorkflowRevisionModel,
    WorkflowRunModel,
    ZeroCostAuthorizationModel,
)
from app.db import Base, utcnow
from app.shared_kernel.ids import new_id


class OutboxEventModel(Base):
    __tablename__ = "outbox_events"
    __table_args__ = (
        CheckConstraint("attempts >= 0", name="ck_outbox_attempts"),
        CheckConstraint("schema_version >= 1", name="ck_outbox_schema_version"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True, nullable=False)
    aggregate_type: Mapped[str] = mapped_column(String(80), nullable=False)
    aggregate_id: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    aggregate_version: Mapped[int] = mapped_column(Integer, nullable=False)
    event_type: Mapped[str] = mapped_column(String(120), nullable=False)
    correlation_id: Mapped[str] = mapped_column(String(64), nullable=False)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    payload: Mapped[Dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    schema_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    published_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    last_error: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    available_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
