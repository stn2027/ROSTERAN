"""status_codes: kode dan keterangan status kehadiran yang diubah dari Pengaturan

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27 10:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0012'
down_revision = '0011'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'status_codes',
        sa.Column('status', sa.String(length=30), primary_key=True),
        sa.Column('code', sa.String(length=4), nullable=False),
        sa.Column('label', sa.String(length=40), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_by', sa.String(length=50), nullable=True),
    )


def downgrade() -> None:
    op.drop_table('status_codes')
