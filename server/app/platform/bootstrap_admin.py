from __future__ import annotations

from app.config import get_settings
from app.contexts.workspace_assets.adapters.identity_service import identity_service


def main() -> None:
    settings = get_settings()
    password = (
        settings.bootstrap_admin_password.get_secret_value()
        if settings.bootstrap_admin_password is not None
        else ""
    )
    if not settings.bootstrap_admin_email or not password:
        raise SystemExit(
            "未配置 YC_BOOTSTRAP_ADMIN_EMAIL 与 YC_BOOTSTRAP_ADMIN_PASSWORD；未创建管理员。"
        )
    result = identity_service.bootstrap_initial_admin(
        email=settings.bootstrap_admin_email,
        password=password,
        display_name=settings.bootstrap_admin_name,
        tenant_name=settings.bootstrap_tenant_name,
        tenant_slug=settings.bootstrap_tenant_slug,
    )
    print(
        "bootstrap_admin: created={created} user_id={user_id} tenant_id={tenant_id} membership_id={membership_id}".format(
            **result
        )
    )


if __name__ == "__main__":
    main()
