import uuid
from datetime import datetime, timezone
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.database import get_db
from app.models.admin import Theme, SystemSetting
from app.schemas.admin import ActiveThemeResponse, PublicConfigResponse, ThemeResponse

router = APIRouter()


def _fallback_presets() -> list[ThemeResponse]:
    now = datetime.now(timezone.utc)
    fonts = {"heading": "Space Grotesk", "body": "Inter", "mono": "JetBrains Mono"}
    return [
        ThemeResponse(
            id=uuid.UUID("00000000-0000-0000-0000-000000000001"),
            name="Neon Cyber",
            description="Deep space dark canvas with electric blue, neon cyan, and purple highlights.",
            palette={
                "bg_main": "#080B14",
                "bg_secondary": "#101526",
                "bg_card": "#141B2D",
                "primary": "#2979FF",
                "secondary": "#00F5FF",
                "accent": "#A855F7",
                "glow_intensity": 0.45,
            },
            fonts=fonts,
            is_default=True,
            is_system=True,
            created_by=None,
            created_at=now,
            updated_at=now,
        )
    ]


@router.get("/themes/active", response_model=ActiveThemeResponse)
async def get_active_theme_and_config(db: AsyncSession = Depends(get_db)):
    """Public endpoint returning the platform's default theme, presets, and public config."""
    themes_res = await db.execute(select(Theme).order_by(Theme.is_default.desc(), Theme.name.asc()))
    themes = themes_res.scalars().all()
    presets = [ThemeResponse.model_validate(t) for t in themes] if themes else _fallback_presets()

    default_theme = next((t for t in presets if t.is_default), presets[0] if presets else None)

    set_res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    sys_setting = set_res.scalar_one_or_none()
    if isinstance(sys_setting, SystemSetting):
        public_config = PublicConfigResponse(
            app_name=sys_setting.app_name,
            maintenance_mode=sys_setting.maintenance_mode,
            registration_enabled=sys_setting.registration_enabled,
        )
        if sys_setting.default_theme_id:
            matched = next((t for t in presets if t.id == sys_setting.default_theme_id), None)
            if matched:
                default_theme = matched
    else:
        public_config = PublicConfigResponse(
            app_name="WebsiteForge",
            maintenance_mode=False,
            registration_enabled=True,
        )

    return ActiveThemeResponse(
        default_theme=default_theme,
        presets=presets,
        public_config=public_config,
    )


@router.get("/public/config", response_model=PublicConfigResponse)
async def get_public_config(db: AsyncSession = Depends(get_db)):
    """Public platform configuration endpoint."""
    set_res = await db.execute(select(SystemSetting).where(SystemSetting.id == 1))
    sys_setting = set_res.scalar_one_or_none()
    if isinstance(sys_setting, SystemSetting):
        return PublicConfigResponse(
            app_name=sys_setting.app_name,
            maintenance_mode=sys_setting.maintenance_mode,
            registration_enabled=sys_setting.registration_enabled,
        )
    return PublicConfigResponse(
        app_name="WebsiteForge",
        maintenance_mode=False,
        registration_enabled=True,
    )
