from __future__ import annotations

from dataclasses import dataclass


ROLE_OWNER = "owner"
ROLE_ADMIN = "admin"
ROLE_REVIEWER = "reviewer"
ROLE_CREATOR = "creator"
ROLE_OPERATOR = "operator"
ROLES = (ROLE_OWNER, ROLE_ADMIN, ROLE_REVIEWER, ROLE_CREATOR, ROLE_OPERATOR)
ADMIN_ROLES = frozenset({ROLE_OWNER, ROLE_ADMIN})


@dataclass(frozen=True)
class AuthContext:
    user_id: str
    tenant_id: str
    membership_id: str
    role: str
    email: str

    @property
    def is_admin(self) -> bool:
        return self.role in ADMIN_ROLES
