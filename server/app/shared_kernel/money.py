from __future__ import annotations

from .errors import ValidationError

HARD_CAP_FEN = 1000
MICROS_PER_FEN = 1_000_000


def ceil_cost_fen(quantity: int, unit_price_micros_fen: int) -> int:
    """Integer-only worst-case pricing rounded up to whole fen."""

    if isinstance(quantity, bool) or isinstance(unit_price_micros_fen, bool):
        raise ValidationError("金额与数量必须为整数")
    if quantity <= 0:
        raise ValidationError("计费数量必须大于 0", code="invalid_quantity")
    if unit_price_micros_fen <= 0:
        raise ValidationError("费率单价必须大于 0", code="invalid_price")
    return (quantity * unit_price_micros_fen + MICROS_PER_FEN - 1) // MICROS_PER_FEN


def validate_tenant_limit(limit_fen: int) -> int:
    if isinstance(limit_fen, bool) or not isinstance(limit_fen, int):
        raise ValidationError("预算上限必须为整数分")
    if limit_fen < 0 or limit_fen > HARD_CAP_FEN:
        raise ValidationError(
            "租户单视频预算上限只能是 0..1000 分；1000 分硬上限不可提高",
            code="hard_cap_violation",
            details={"hard_cap_fen": HARD_CAP_FEN, "requested_limit_fen": limit_fen},
        )
    return limit_fen
