from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.shared_kernel.clock import ensure_utc
from app.shared_kernel.errors import PricingUnknownError
from app.shared_kernel.money import ceil_cost_fen


@dataclass(frozen=True)
class PriceRateSnapshot:
    id: str
    provider: str
    model: str
    capability: str
    unit: str
    pricing_variant: str
    unit_price_micros_fen: int
    currency: str
    tax_mode: str
    effective_from: datetime
    effective_to: datetime | None
    status: str
    pricing_version: int
    max_units: int | None = None


def validate_rate_for_use(
    rate: PriceRateSnapshot | None,
    *,
    now: datetime,
    provider: str,
    model: str,
    capability: str,
    unit: str,
    pricing_variant: str,
    quantity: int,
) -> PriceRateSnapshot:
    """Reject missing, expired, retired, mismatched and under-covered rates before any call."""

    if quantity <= 0:
        raise PricingUnknownError(
            "计费数量必须大于 0",
            code="invalid_quantity",
            details={"reason": "invalid_quantity"},
        )
    if rate is None:
        raise PricingUnknownError(
            details={
                "reason": "rate_not_found",
                "provider": provider,
                "model": model,
                "capability": capability,
                "unit": unit,
                "pricing_variant": pricing_variant,
            }
        )
    reason = None
    if rate.status != "active":
        reason = "rate_not_active"
    elif (
        rate.provider,
        rate.model,
        rate.capability,
        rate.unit,
        rate.pricing_variant,
    ) != (provider, model, capability, unit, pricing_variant):
        reason = "rate_parameters_not_covered"
    elif rate.currency != "CNY":
        reason = "unsupported_currency"
    elif rate.unit_price_micros_fen <= 0:
        reason = "invalid_rate_price"
    elif ensure_utc(rate.effective_from) > now:
        reason = "rate_not_yet_effective"
    elif rate.effective_to is not None and ensure_utc(rate.effective_to) <= now:
        reason = "rate_expired"
    elif rate.max_units is not None and quantity > rate.max_units:
        reason = "quantity_exceeds_rate_coverage"
    if reason is not None:
        raise PricingUnknownError(
            details={
                "reason": reason,
                "rate_id": rate.id,
                "pricing_version": rate.pricing_version,
                "provider": provider,
                "model": model,
                "capability": capability,
                "unit": unit,
                "pricing_variant": pricing_variant,
            },
        )
    return rate


def worst_case_fen(rate: PriceRateSnapshot, quantity: int) -> int:
    return ceil_cost_fen(quantity, rate.unit_price_micros_fen)
