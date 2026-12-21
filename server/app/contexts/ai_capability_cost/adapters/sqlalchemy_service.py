from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.contexts.ai_capability_cost.adapters.models import (
    BudgetHoldModel,
    CostLedgerEntryModel,
    PriceRateModel,
    VideoBudgetModel,
)
from app.contexts.ai_capability_cost.application.contracts import (
    PriceRateCommand,
    QuoteItem,
    ReserveCommand,
)
from app.contexts.ai_capability_cost.domain.budget import (
    BudgetCounters,
    assert_invariant,
    mark_uncertain as domain_mark_uncertain,
    release_hold as domain_release_hold,
    reserve as domain_reserve,
    settle_hold as domain_settle_hold,
)
from app.contexts.ai_capability_cost.domain.pricing import (
    PriceRateSnapshot,
    validate_rate_for_use,
    worst_case_fen,
)
from app.contexts.workspace_assets.adapters.persistence.models import TenantModel
from app.platform.messaging.outbox import append_outbox, budget_event
from app.platform.persistence.context import tenant_session
from app.shared_kernel.clock import ensure_utc, utcnow
from app.shared_kernel.errors import (
    AuthorizationError,
    BudgetBlockedError,
    ConflictError,
    IdempotencyConflictError,
    NotFoundError,
    PricingUnknownError,
    ValidationError,
)
from app.shared_kernel.events import new_event
from app.shared_kernel.ids import new_id
from app.shared_kernel.money import ceil_cost_fen, validate_tenant_limit
from app.shared_kernel.principal import AuthContext

SUGGESTIONS = [
    "降低分辨率或缩短生成时长",
    "减少生成镜头、图片或配音字数",
    "改用已授权上传素材、手工录制或本机 FFmpeg 处理",
]


def _iso(value: Optional[datetime]) -> Optional[str]:
    return None if value is None else ensure_utc(value).isoformat()


def _fingerprint(command: ReserveCommand) -> str:
    item = command.item
    canonical = {
        "provider": item.provider,
        "model": item.model,
        "capability": item.capability,
        "unit": item.unit,
        "pricing_variant": item.pricing_variant,
        "quantity": item.quantity,
        "stage_key": command.stage_key,
        "attempt_no": command.attempt_no,
        "workflow_run_id": command.workflow_run_id,
        "task_id": command.task_id,
    }
    return hashlib.sha256(json.dumps(canonical, sort_keys=True, ensure_ascii=True).encode("utf-8")).hexdigest()


class BudgetService:
    """PostgreSQL row-lock backed budget guard and cost application service."""

    def __init__(self, clock=utcnow) -> None:
        self._clock = clock

    def _now(self) -> datetime:
        return ensure_utc(self._clock())

    def _require_admin(self, principal: AuthContext, message: str = "仅 Owner/Admin 可执行预算核对或维护费率") -> None:
        if not principal.is_admin:
            raise AuthorizationError(message)

    @staticmethod
    def _counters(row: VideoBudgetModel) -> BudgetCounters:
        counters = BudgetCounters(
            limit_fen=row.limit_fen,
            spent_fen=row.spent_fen,
            reserved_fen=row.reserved_fen,
            uncertain_fen=row.uncertain_fen,
            overage_fen=row.overage_fen,
            status=row.status,
            billing_exception=row.billing_exception,
        )
        assert_invariant(counters)
        return counters

    @staticmethod
    def _apply(row: VideoBudgetModel, counters: BudgetCounters) -> None:
        assert_invariant(counters)
        row.limit_fen = counters.limit_fen
        row.spent_fen = counters.spent_fen
        row.reserved_fen = counters.reserved_fen
        row.uncertain_fen = counters.uncertain_fen
        row.overage_fen = counters.overage_fen
        row.status = counters.status
        row.billing_exception = counters.billing_exception
        row.version += 1
        row.updated_at = utcnow()

    @staticmethod
    def _budget_dict(row: VideoBudgetModel) -> Dict[str, Any]:
        counters = BudgetService._counters(row)
        return {
            "id": row.id,
            "video_id": row.video_id,
            "created_by": row.created_by,
            "limit_fen": row.limit_fen,
            "spent_fen": row.spent_fen,
            "reserved_fen": row.reserved_fen,
            "uncertain_fen": row.uncertain_fen,
            "overage_fen": row.overage_fen,
            "remaining_fen": counters.remaining_fen,
            "committed_fen": counters.committed_capacity_fen,
            "total_billed_fen": row.spent_fen + row.overage_fen,
            "currency": row.currency,
            "status": row.status,
            "billing_exception": row.billing_exception,
            "billing_exception_reason": row.billing_exception_reason,
            "hard_cap_fen": 1000,
            "version": row.version,
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }

    @staticmethod
    def _rate_dict(row: PriceRateModel) -> Dict[str, Any]:
        return {
            "id": row.id,
            "provider": row.provider,
            "model": row.model,
            "capability": row.capability,
            "unit": row.unit,
            "pricing_variant": row.pricing_variant,
            "unit_price_micros_fen": row.unit_price_micros_fen,
            "currency": row.currency,
            "tax_mode": row.tax_mode,
            "effective_from": _iso(row.effective_from),
            "effective_to": _iso(row.effective_to),
            "max_units": row.max_units,
            "source_url": row.source_url,
            "source_verified_at": _iso(row.source_verified_at),
            "status": row.status,
            "pricing_version": row.pricing_version,
            "created_at": _iso(row.created_at),
        }

    @staticmethod
    def _hold_dict(row: BudgetHoldModel) -> Dict[str, Any]:
        return {
            "id": row.id,
            "budget_id": row.budget_id,
            "workflow_run_id": row.workflow_run_id,
            "stage_key": row.stage_key,
            "task_id": row.task_id,
            "attempt_no": row.attempt_no,
            "idempotency_key": row.idempotency_key,
            "provider": row.provider,
            "model": row.model,
            "capability": row.capability,
            "unit": row.unit,
            "pricing_variant": row.pricing_variant,
            "max_units": row.max_units,
            "rate_id": row.rate_id,
            "unit_price_micros_fen": row.unit_price_micros_fen,
            "pricing_version": row.pricing_version,
            "pricing_snapshot": row.pricing_snapshot,
            "reserved_fen": row.reserved_fen,
            "status": row.status,
            "provider_receipt_ref": row.provider_receipt_ref,
            "expires_at": _iso(row.expires_at),
            "created_at": _iso(row.created_at),
            "updated_at": _iso(row.updated_at),
        }

    @staticmethod
    def _ledger_dict(row: CostLedgerEntryModel) -> Dict[str, Any]:
        return {
            "id": row.id,
            "budget_id": row.budget_id,
            "hold_id": row.hold_id,
            "video_id": row.video_id,
            "workflow_run_id": row.workflow_run_id,
            "task_id": row.task_id,
            "stage_key": row.stage_key,
            "attempt_no": row.attempt_no,
            "provider": row.provider,
            "model": row.model,
            "metric_kind": row.metric_kind,
            "quantity": row.quantity,
            "unit_price": row.unit_price,
            "pricing_version": row.pricing_version,
            "estimated_fen": row.estimated_fen,
            "actual_fen": row.actual_fen,
            "currency": row.currency,
            "billable": row.billable,
            "provider_receipt_id": row.provider_receipt_id,
            "occurred_at": _iso(row.occurred_at),
            "entry_kind": row.entry_kind,
        }

    def _load_budget(
        self, session: Session, principal: AuthContext, budget_id: str, *, lock: bool = False
    ) -> VideoBudgetModel:
        stmt = select(VideoBudgetModel).where(
            VideoBudgetModel.id == budget_id, VideoBudgetModel.tenant_id == principal.tenant_id
        )
        if lock:
            stmt = stmt.with_for_update()
        row = session.scalar(stmt)
        if row is None:
            raise NotFoundError("视频预算不存在", code="budget_not_found")
        if not principal.is_admin and row.created_by != principal.user_id:
            # Do not reveal another tenant member's private video cost.
            raise NotFoundError("视频预算不存在", code="budget_not_found")
        return row

    @staticmethod
    def _access_filter(principal: AuthContext):
        condition = VideoBudgetModel.tenant_id == principal.tenant_id
        if not principal.is_admin:
            condition = condition & (VideoBudgetModel.created_by == principal.user_id)
        return condition

    def create_budget(self, principal: AuthContext, video_id: Optional[str]) -> Dict[str, Any]:
        video = (video_id or new_id()).strip()
        if not video or len(video) > 64:
            raise ValidationError("video_id 长度必须在 1..64 之间")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self.create_budget_in_session(session, principal, video, now=now)
            return self._budget_dict(budget)

    def create_budget_in_session(
        self,
        session: Session,
        principal: AuthContext,
        video_id: str,
        *,
        now: Optional[datetime] = None,
    ) -> VideoBudgetModel:
        """Idempotency-free atomic insert helper for callers already inside a tenant transaction."""

        video = video_id.strip()
        if not video or len(video) > 64:
            raise ValidationError("video_id 长度必须在 1..64 之间")
        now = now or self._now()
        tenant = session.scalar(
            select(TenantModel).where(TenantModel.id == principal.tenant_id).with_for_update()
        )
        if tenant is None:
            raise NotFoundError("租户不存在", code="tenant_not_found")
        limit = min(1000, validate_tenant_limit(tenant.default_video_limit_fen))
        existing = session.scalar(
            select(VideoBudgetModel).where(
                VideoBudgetModel.tenant_id == principal.tenant_id,
                VideoBudgetModel.video_id == video,
            )
        )
        if existing is not None:
            raise ConflictError("该视频已存在预算账户；重试不会重置预算", code="budget_already_exists")
        budget = VideoBudgetModel(
            id=new_id(),
            tenant_id=principal.tenant_id,
            video_id=video,
            created_by=principal.user_id,
            limit_fen=limit,
            status="active",
            version=1,
            created_at=now,
            updated_at=now,
        )
        session.add(budget)
        session.flush()
        append_outbox(
            session,
            budget_event(
                "VideoBudgetCreated",
                tenant_id=principal.tenant_id,
                budget_id=budget.id,
                version=budget.version,
                payload={"video_id": video, "limit_fen": limit, "tenant_cap_fen": tenant.default_video_limit_fen},
            ),
        )
        return budget

    def list_budgets(self, principal: AuthContext, limit: int, offset: int) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            condition = self._access_filter(principal)
            total, sum_limit, sum_spent, sum_reserved, sum_uncertain, sum_overage = session.execute(
                select(
                    func.count(),
                    func.coalesce(func.sum(VideoBudgetModel.limit_fen), 0),
                    func.coalesce(func.sum(VideoBudgetModel.spent_fen), 0),
                    func.coalesce(func.sum(VideoBudgetModel.reserved_fen), 0),
                    func.coalesce(func.sum(VideoBudgetModel.uncertain_fen), 0),
                    func.coalesce(func.sum(VideoBudgetModel.overage_fen), 0),
                ).where(condition)
            ).one()
            rows = list(
                session.scalars(
                    select(VideoBudgetModel)
                    .where(condition)
                    .order_by(VideoBudgetModel.created_at.desc(), VideoBudgetModel.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            return {
                "items": [self._budget_dict(row) for row in rows],
                "total": int(total),
                "limit": limit,
                "offset": offset,
                "aggregate": {
                    "budget_count": int(total),
                    "limit_fen": int(sum_limit),
                    "spent_fen": int(sum_spent),
                    "reserved_fen": int(sum_reserved),
                    "uncertain_fen": int(sum_uncertain),
                    "overage_fen": int(sum_overage),
                    "remaining_fen": int(sum_limit) - int(sum_spent) - int(sum_reserved) - int(sum_uncertain),
                    "total_billed_fen": int(sum_spent) + int(sum_overage),
                },
            }

    def get_budget(self, principal: AuthContext, budget_id: str) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            return self._budget_dict(self._load_budget(session, principal, budget_id))

    def _find_rate(
        self,
        session: Session,
        principal: AuthContext,
        item: QuoteItem,
        now: datetime,
    ) -> PriceRateModel:
        base = select(PriceRateModel).where(
            PriceRateModel.tenant_id == principal.tenant_id,
            PriceRateModel.provider == item.provider,
            PriceRateModel.model == item.model,
            PriceRateModel.capability == item.capability,
            PriceRateModel.unit == item.unit,
            PriceRateModel.pricing_variant == item.pricing_variant,
        )
        row = session.scalar(
            base.where(PriceRateModel.status == "active")
            .order_by(PriceRateModel.effective_from.desc(), PriceRateModel.pricing_version.desc())
            .limit(1)
        )
        if row is None:
            row = session.scalar(
                base.order_by(PriceRateModel.effective_from.desc(), PriceRateModel.pricing_version.desc()).limit(1)
            )
        snapshot = None
        if row is not None:
            snapshot = PriceRateSnapshot(
                id=row.id,
                provider=row.provider,
                model=row.model,
                capability=row.capability,
                unit=row.unit,
                pricing_variant=row.pricing_variant,
                unit_price_micros_fen=row.unit_price_micros_fen,
                currency=row.currency,
                tax_mode=row.tax_mode,
                effective_from=row.effective_from,
                effective_to=row.effective_to,
                status=row.status,
                pricing_version=row.pricing_version,
                max_units=row.max_units,
            )
        validated = validate_rate_for_use(
            snapshot,
            now=now,
            provider=item.provider,
            model=item.model,
            capability=item.capability,
            unit=item.unit,
            pricing_variant=item.pricing_variant,
            quantity=item.quantity,
        )
        assert row is not None
        return row

    def _rate_snapshot(self, row: PriceRateModel) -> Dict[str, Any]:
        return self._rate_dict(row)

    def quote(self, principal: AuthContext, budget_id: str, items: List[QuoteItem]) -> Dict[str, Any]:
        if not items:
            raise ValidationError("报价至少需要一项用量")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id)
            remaining = self._counters(budget).remaining_fen
            priced_items = []
            total = 0
            priced = True
            blocker = None
            for index, item in enumerate(items):
                line: Dict[str, Any] = {
                    "index": index,
                    "provider": item.provider,
                    "model": item.model,
                    "capability": item.capability,
                    "unit": item.unit,
                    "pricing_variant": item.pricing_variant,
                    "quantity": item.quantity,
                    "priced": False,
                    "quoted_fen": None,
                    "rate_id": None,
                    "pricing_version": None,
                    "reason": None,
                }
                try:
                    rate = self._find_rate(session, principal, item, now)
                    quoted = worst_case_fen(
                        PriceRateSnapshot(
                            id=rate.id,
                            provider=rate.provider,
                            model=rate.model,
                            capability=rate.capability,
                            unit=rate.unit,
                            pricing_variant=rate.pricing_variant,
                            unit_price_micros_fen=rate.unit_price_micros_fen,
                            currency=rate.currency,
                            tax_mode=rate.tax_mode,
                            effective_from=rate.effective_from,
                            effective_to=rate.effective_to,
                            status=rate.status,
                            pricing_version=rate.pricing_version,
                            max_units=rate.max_units,
                        ),
                        item.quantity,
                    )
                    line.update(
                        {
                            "priced": True,
                            "quoted_fen": quoted,
                            "rate_id": rate.id,
                            "pricing_version": rate.pricing_version,
                        }
                    )
                    total += quoted
                except PricingUnknownError as exc:
                    priced = False
                    if blocker is None:
                        blocker = exc.details.get("reason", exc.code)
                    line["reason"] = exc.details.get("reason", exc.code)
                priced_items.append(line)
            blocked = budget.status in {"budget_blocked", "closed"} or budget.billing_exception
            affordable = priced and not blocked and total <= remaining
            if blocked:
                shortfall = max(0, total - remaining)
            elif not priced:
                shortfall = None
            else:
                shortfall = max(0, total - remaining)
            return {
                "budget_id": budget.id,
                "priced": priced,
                "affordable": affordable,
                "blocked": blocked,
                "block_reason": blocker if not priced else ("budget_blocked" if blocked else None),
                "items": priced_items,
                "total_fen": total if priced else None,
                "available_fen": remaining,
                "shortfall_fen": shortfall,
                "suggestions": [] if affordable else SUGGESTIONS,
                "pricing_version_set": sorted(
                    {line["pricing_version"] for line in priced_items if line["pricing_version"] is not None}
                ),
                "quoted_at": _iso(now),
            }

    def reserve(self, principal: AuthContext, budget_id: str, command: ReserveCommand) -> Dict[str, Any]:
        key = command.idempotency_key.strip()
        if not key or len(key) > 160:
            raise ValidationError("必须提供 1..160 字符的幂等键", code="idempotency_key_required")
        fingerprint = _fingerprint(command)
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            # Serialize the same idempotency key even if two concurrent requests target different
            # budget ids. The budget row lock below still serializes all reservations per video.
            if session.get_bind().dialect.name == "postgresql":
                session.execute(
                    text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"),
                    {"key": f"{principal.tenant_id}:idempotency:{key}"},
                )
            budget = self._load_budget(session, principal, budget_id, lock=True)
            existing = session.scalar(
                select(BudgetHoldModel).where(
                    BudgetHoldModel.tenant_id == principal.tenant_id,
                    BudgetHoldModel.idempotency_key == key,
                )
            )
            if existing is not None:
                if existing.request_fingerprint != fingerprint or existing.budget_id != budget.id:
                    raise IdempotencyConflictError(details={"idempotency_key": key})
                return {"hold": self._hold_dict(existing), "budget": self._budget_dict(budget), "replayed": True}
            counters = self._counters(budget)
            rate = self._find_rate(session, principal, command.item, now)
            snapshot = PriceRateSnapshot(
                id=rate.id,
                provider=rate.provider,
                model=rate.model,
                capability=rate.capability,
                unit=rate.unit,
                pricing_variant=rate.pricing_variant,
                unit_price_micros_fen=rate.unit_price_micros_fen,
                currency=rate.currency,
                tax_mode=rate.tax_mode,
                effective_from=rate.effective_from,
                effective_to=rate.effective_to,
                status=rate.status,
                pricing_version=rate.pricing_version,
                max_units=rate.max_units,
            )
            reserved_fen = worst_case_fen(snapshot, command.item.quantity)
            updated = domain_reserve(counters, reserved_fen)
            self._apply(budget, updated)
            hold = BudgetHoldModel(
                id=new_id(),
                tenant_id=principal.tenant_id,
                budget_id=budget.id,
                workflow_run_id=command.workflow_run_id,
                stage_key=command.stage_key,
                task_id=command.task_id,
                attempt_no=command.attempt_no,
                idempotency_key=key,
                request_fingerprint=fingerprint,
                provider=rate.provider,
                model=rate.model,
                capability=rate.capability,
                unit=rate.unit,
                pricing_variant=rate.pricing_variant,
                metric_kind=rate.unit,
                max_units=command.item.quantity,
                rate_id=rate.id,
                unit_price_micros_fen=rate.unit_price_micros_fen,
                pricing_version=rate.pricing_version,
                pricing_snapshot=self._rate_snapshot(rate),
                reserved_fen=reserved_fen,
                status="held",
                expires_at=now + timedelta(seconds=get_settings().budget_hold_ttl_seconds),
                created_at=now,
                updated_at=now,
            )
            session.add(hold)
            session.flush()
            append_outbox(
                session,
                budget_event(
                    "BudgetHoldCreated",
                    tenant_id=principal.tenant_id,
                    budget_id=budget.id,
                    version=budget.version,
                    payload={
                        "hold_id": hold.id,
                        "stage_key": hold.stage_key,
                        "provider": hold.provider,
                        "model": hold.model,
                        "attempt_no": hold.attempt_no,
                        "reserved_fen": hold.reserved_fen,
                        "remaining_fen": updated.remaining_fen,
                    },
                ),
            )
            if updated.status == "exhausted":
                append_outbox(
                    session,
                    budget_event(
                        "BudgetExhausted",
                        tenant_id=principal.tenant_id,
                        budget_id=budget.id,
                        version=budget.version,
                        payload={"remaining_fen": 0},
                    ),
                )
            return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": False}

    def _load_hold(self, session: Session, principal: AuthContext, budget_id: str, hold_id: str) -> BudgetHoldModel:
        hold = session.scalar(
            select(BudgetHoldModel)
            .where(
                BudgetHoldModel.id == hold_id,
                BudgetHoldModel.budget_id == budget_id,
                BudgetHoldModel.tenant_id == principal.tenant_id,
            )
            .with_for_update()
        )
        if hold is None:
            raise NotFoundError("预算预留不存在", code="hold_not_found")
        return hold

    def _append_ledger(
        self,
        session: Session,
        *,
        principal: AuthContext,
        budget: VideoBudgetModel,
        hold: BudgetHoldModel,
        entry_kind: str,
        quantity: int,
        estimated_fen: int,
        actual_fen: int,
        provider_receipt_id: Optional[str] = None,
        now: Optional[datetime] = None,
    ) -> None:
        session.add(
            CostLedgerEntryModel(
                id=new_id(),
                tenant_id=principal.tenant_id,
                budget_id=budget.id,
                hold_id=hold.id,
                video_id=budget.video_id,
                workflow_run_id=hold.workflow_run_id,
                task_id=hold.task_id,
                stage_key=hold.stage_key,
                attempt_no=hold.attempt_no,
                provider=hold.provider,
                model=hold.model,
                metric_kind=hold.metric_kind,
                quantity=quantity,
                unit_price=hold.unit_price_micros_fen,
                pricing_version=hold.pricing_version,
                estimated_fen=estimated_fen,
                actual_fen=actual_fen,
                currency="CNY",
                billable=True,
                provider_receipt_id=provider_receipt_id,
                occurred_at=now or utcnow(),
                entry_kind=entry_kind,
            )
        )

    def begin_settling(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]:
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id, lock=True)
            hold = self._load_hold(session, principal, budget_id, hold_id)
            if hold.status != "held":
                raise ConflictError("hold 不是待调用状态", code="hold_not_held", details={"status": hold.status})
            if ensure_utc(hold.expires_at) <= now:
                raise ConflictError("hold 已过期，付费调用未获授权", code="hold_expired")
            hold.status = "settling"
            hold.updated_at = now
            budget.version += 1
            budget.updated_at = now
            session.flush()
            append_outbox(
                session,
                budget_event(
                    "BudgetHoldStarted",
                    tenant_id=principal.tenant_id,
                    budget_id=budget.id,
                    version=budget.version,
                    payload={"hold_id": hold.id, "expires_at": _iso(hold.expires_at)},
                ),
            )
            return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget)}

    def settle(
        self,
        principal: AuthContext,
        budget_id: str,
        hold_id: str,
        actual_units: int,
        provider_receipt_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._require_admin(principal)
        if isinstance(actual_units, bool) or not isinstance(actual_units, int) or actual_units < 0:
            raise ValidationError("实际用量必须为非负整数", code="invalid_actual_units")
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id, lock=True)
            hold = self._load_hold(session, principal, budget_id, hold_id)
            if hold.status in {"settled", "exception"}:
                existing_charge = session.scalar(
                    select(CostLedgerEntryModel).where(
                        CostLedgerEntryModel.hold_id == hold.id, CostLedgerEntryModel.entry_kind == "charge"
                    )
                )
                if existing_charge is not None and existing_charge.quantity != actual_units:
                    raise ConflictError("hold 已按不同用量结算", code="hold_already_settled")
                return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": True}
            if hold.status == "released":
                raise ConflictError("hold 已确认未计费释放，不能再次结算", code="hold_already_released")
            actual_fen = 0 if actual_units == 0 else ceil_cost_fen(actual_units, hold.unit_price_micros_fen)
            counters = self._counters(budget)
            settlement = domain_settle_hold(counters, hold.status, hold.reserved_fen, actual_fen)
            self._apply(budget, settlement.counters)
            hold.status = "exception" if settlement.billing_exception else "settled"
            hold.provider_receipt_ref = provider_receipt_id
            hold.updated_at = now
            if settlement.billing_exception:
                reason = (
                    f"actual_fen={actual_fen} exceeds reserved_fen={hold.reserved_fen}"
                    if actual_fen > hold.reserved_fen
                    else f"unbudgeted overage_fen={settlement.overage_fen}"
                )
                budget.billing_exception = True
                budget.billing_exception_reason = reason
            self._append_ledger(
                session,
                principal=principal,
                budget=budget,
                hold=hold,
                entry_kind="charge",
                quantity=actual_units,
                estimated_fen=hold.reserved_fen,
                actual_fen=actual_fen,
                provider_receipt_id=provider_receipt_id,
                now=now,
            )
            if actual_fen < hold.reserved_fen:
                self._append_ledger(
                    session,
                    principal=principal,
                    budget=budget,
                    hold=hold,
                    entry_kind="release",
                    quantity=0,
                    estimated_fen=hold.reserved_fen - actual_fen,
                    actual_fen=0,
                    provider_receipt_id=provider_receipt_id,
                    now=now,
                )
            if settlement.billing_exception:
                self._append_ledger(
                    session,
                    principal=principal,
                    budget=budget,
                    hold=hold,
                    entry_kind="error",
                    quantity=actual_units,
                    estimated_fen=hold.reserved_fen,
                    actual_fen=actual_fen,
                    provider_receipt_id=provider_receipt_id,
                    now=now,
                )
                append_outbox(
                    session,
                    budget_event(
                        "BillingExceptionRaised",
                        tenant_id=principal.tenant_id,
                        budget_id=budget.id,
                        version=budget.version,
                        payload={
                            "hold_id": hold.id,
                            "actual_fen": actual_fen,
                            "reserved_fen": hold.reserved_fen,
                            "booked_fen": settlement.booked_fen,
                            "overage_fen": settlement.overage_fen,
                            "reason": budget.billing_exception_reason,
                        },
                    ),
                )
            else:
                append_outbox(
                    session,
                    budget_event(
                        "BudgetHoldSettled",
                        tenant_id=principal.tenant_id,
                        budget_id=budget.id,
                        version=budget.version,
                        payload={
                            "hold_id": hold.id,
                            "actual_fen": actual_fen,
                            "released_fen": max(0, hold.reserved_fen - actual_fen),
                            "remaining_fen": settlement.counters.remaining_fen,
                        },
                    ),
                )
            session.flush()
            return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": False}

    def mark_uncertain(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]:
        self._require_admin(principal)
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id, lock=True)
            hold = self._load_hold(session, principal, budget_id, hold_id)
            if hold.status == "uncertain":
                return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": True}
            if hold.status not in {"held", "settling"}:
                raise ConflictError("hold 已处于终态，不能转为不确定", code="hold_already_terminal")
            counters = self._counters(budget)
            updated = domain_mark_uncertain(counters, hold.status, hold.reserved_fen)
            self._apply(budget, updated)
            hold.status = "uncertain"
            hold.updated_at = now
            self._append_ledger(
                session,
                principal=principal,
                budget=budget,
                hold=hold,
                entry_kind="error",
                quantity=hold.max_units,
                estimated_fen=hold.reserved_fen,
                actual_fen=hold.reserved_fen,
                now=now,
            )
            session.flush()
            append_outbox(
                session,
                budget_event(
                    "BudgetUncertain",
                    tenant_id=principal.tenant_id,
                    budget_id=budget.id,
                    version=budget.version,
                    payload={
                        "hold_id": hold.id,
                        "uncertain_fen": updated.uncertain_fen,
                        "reserved_fen": hold.reserved_fen,
                        "remaining_fen": updated.remaining_fen,
                    },
                ),
            )
            return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": False}

    def release(self, principal: AuthContext, budget_id: str, hold_id: str) -> Dict[str, Any]:
        self._require_admin(principal)
        now = self._now()
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id, lock=True)
            hold = self._load_hold(session, principal, budget_id, hold_id)
            if hold.status == "released":
                return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": True}
            if hold.status not in {"held", "settling", "uncertain"}:
                raise ConflictError("hold 已结算或异常，不能作为未计费释放", code="hold_already_terminal")
            counters = self._counters(budget)
            updated = domain_release_hold(counters, hold.status, hold.reserved_fen)
            self._apply(budget, updated)
            hold.status = "released"
            hold.updated_at = now
            self._append_ledger(
                session,
                principal=principal,
                budget=budget,
                hold=hold,
                entry_kind="release",
                quantity=0,
                estimated_fen=hold.reserved_fen,
                actual_fen=0,
                now=now,
            )
            session.flush()
            append_outbox(
                session,
                budget_event(
                    "BudgetHoldReleased",
                    tenant_id=principal.tenant_id,
                    budget_id=budget.id,
                    version=budget.version,
                    payload={
                        "hold_id": hold.id,
                        "released_fen": hold.reserved_fen,
                        "remaining_fen": updated.remaining_fen,
                    },
                ),
            )
            return {"hold": self._hold_dict(hold), "budget": self._budget_dict(budget), "replayed": False}

    def list_ledger(
        self,
        principal: AuthContext,
        budget_id: str,
        limit: int,
        offset: int,
        stage_key: Optional[str] = None,
        provider: Optional[str] = None,
        attempt_no: Optional[int] = None,
    ) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            budget = self._load_budget(session, principal, budget_id)
            conditions = [
                CostLedgerEntryModel.budget_id == budget.id,
                CostLedgerEntryModel.tenant_id == principal.tenant_id,
            ]
            if stage_key is not None:
                conditions.append(CostLedgerEntryModel.stage_key == stage_key)
            if provider is not None:
                conditions.append(CostLedgerEntryModel.provider == provider)
            if attempt_no is not None:
                conditions.append(CostLedgerEntryModel.attempt_no == attempt_no)
            total = session.scalar(select(func.count()).select_from(CostLedgerEntryModel).where(*conditions)) or 0
            charge_total = session.scalar(
                select(func.coalesce(func.sum(CostLedgerEntryModel.actual_fen), 0)).where(
                    *conditions, CostLedgerEntryModel.entry_kind == "charge"
                )
            )
            rows = list(
                session.scalars(
                    select(CostLedgerEntryModel)
                    .where(*conditions)
                    .order_by(CostLedgerEntryModel.occurred_at.desc(), CostLedgerEntryModel.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            return {
                "items": [self._ledger_dict(row) for row in rows],
                "total": int(total),
                "limit": limit,
                "offset": offset,
                "total_charge_fen": int(charge_total),
            }

    def create_rate(self, principal: AuthContext, command: PriceRateCommand) -> Dict[str, Any]:
        self._require_admin(principal, "仅 Owner/Admin 可维护费率表")
        now = self._now()
        for field_name in ("provider", "model", "capability", "unit", "pricing_variant", "source_url"):
            if not str(getattr(command, field_name)).strip():
                raise ValidationError(f"{field_name} 不能为空")
        if command.unit_price_micros_fen <= 0:
            raise ValidationError("费率单价必须为正整数微元", code="invalid_price")
        if command.max_units is not None and command.max_units <= 0:
            raise ValidationError("费率最大覆盖用量必须大于 0")
        effective_from = ensure_utc(command.effective_from or now)
        effective_to = ensure_utc(command.effective_to) if command.effective_to is not None else None
        if effective_to is not None and effective_to <= effective_from:
            raise ValidationError("费率失效时间必须晚于生效时间")
        verified = ensure_utc(command.source_verified_at)
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            latest_version = session.scalar(
                select(func.coalesce(func.max(PriceRateModel.pricing_version), 0)).where(
                    PriceRateModel.tenant_id == principal.tenant_id,
                    PriceRateModel.provider == command.provider.strip(),
                    PriceRateModel.model == command.model.strip(),
                    PriceRateModel.capability == command.capability.strip(),
                    PriceRateModel.unit == command.unit.strip(),
                    PriceRateModel.pricing_variant == command.pricing_variant.strip(),
                )
            ) or 0
            row = PriceRateModel(
                id=new_id(),
                tenant_id=principal.tenant_id,
                provider=command.provider.strip(),
                model=command.model.strip(),
                capability=command.capability.strip(),
                unit=command.unit.strip(),
                pricing_variant=command.pricing_variant.strip(),
                unit_price_micros_fen=command.unit_price_micros_fen,
                currency="CNY",
                tax_mode=command.tax_mode.strip() or "tax_inclusive",
                effective_from=effective_from,
                effective_to=effective_to,
                max_units=command.max_units,
                source_url=command.source_url.strip(),
                source_verified_at=verified,
                status="active",
                pricing_version=int(latest_version) + 1,
                created_by=principal.user_id,
                created_at=now,
            )
            session.add(row)
            session.flush()
            append_outbox(
                session,
                new_event(
                    "PriceRatePublished",
                    "PriceRate",
                    row.id,
                    row.pricing_version,
                    principal.tenant_id,
                    payload={"provider": row.provider, "model": row.model, "unit_price_micros_fen": row.unit_price_micros_fen},
                ),
            )
            return self._rate_dict(row)

    def list_rates(
        self, principal: AuthContext, limit: int, offset: int, active_only: bool = False
    ) -> Dict[str, Any]:
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            condition = PriceRateModel.tenant_id == principal.tenant_id
            if active_only:
                condition = condition & (PriceRateModel.status == "active")
            total = session.scalar(select(func.count()).select_from(PriceRateModel).where(condition)) or 0
            rows = list(
                session.scalars(
                    select(PriceRateModel)
                    .where(condition)
                    .order_by(PriceRateModel.created_at.desc(), PriceRateModel.id.desc())
                    .limit(limit)
                    .offset(offset)
                )
            )
            return {"items": [self._rate_dict(row) for row in rows], "total": int(total), "limit": limit, "offset": offset}

    def retire_rate(self, principal: AuthContext, rate_id: str) -> Dict[str, Any]:
        self._require_admin(principal, "仅 Owner/Admin 可维护费率表")
        with tenant_session(principal.tenant_id, principal.user_id) as session:
            row = session.scalar(
                select(PriceRateModel).where(PriceRateModel.id == rate_id).with_for_update()
            )
            if row is None:
                raise NotFoundError("费率不存在", code="rate_not_found")
            row.status = "retired"
            session.flush()
            return self._rate_dict(row)


budget_service = BudgetService()
