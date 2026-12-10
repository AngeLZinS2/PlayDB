"""Indices parciais em steam_promocoes para consultas de promocoes ativas.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-10
"""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_steam_promocoes_ativa_is_true_app_pais "
        "ON public.steam_promocoes (app_id, pais) WHERE (ativa IS TRUE)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_steam_promocoes_ativa_is_true_pais_desconto "
        "ON public.steam_promocoes (pais, desconto_percentual DESC) WHERE (ativa IS TRUE)"
    )
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_steam_promocoes_ativa_pais_desconto "
        "ON public.steam_promocoes (pais, desconto_percentual DESC) WHERE ativa"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS public.ix_steam_promocoes_ativa_pais_desconto")
    op.execute("DROP INDEX IF EXISTS public.ix_steam_promocoes_ativa_is_true_pais_desconto")
    op.execute("DROP INDEX IF EXISTS public.ix_steam_promocoes_ativa_is_true_app_pais")
