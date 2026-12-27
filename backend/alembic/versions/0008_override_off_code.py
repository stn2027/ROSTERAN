"""roster_overrides.off_code (R = roster) + shift dasar K (Kerja) untuk lembar jadwal manual

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-16 14:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0008'
down_revision = '0007'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('roster_overrides', sa.Column('off_code', sa.String(length=4), nullable=True))
    conn = op.get_bind()
    if not conn.execute(sa.text("SELECT 1 FROM shifts WHERE upper(code) = 'K'")).first():
        # jam default, bisa diubah admin di tab Shift
        conn.execute(sa.text(
            "INSERT INTO shifts (code, name, start_time, end_time, break_minutes, late_tolerance, early_tolerance, "
            "window_before, window_after, color, require_checkout, is_active) "
            "VALUES ('K', 'Kerja', '08:00', '17:00', 60, 5, 0, 180, 300, '#0FA3B1', true, true)"))


def downgrade() -> None:
    op.drop_column('roster_overrides', 'off_code')
