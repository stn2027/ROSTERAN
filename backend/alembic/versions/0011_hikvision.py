"""devices: merek mesin (zk / hikvision), login ISAPI, penahan login ditolak, jumlah wajah

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-25 19:30:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0011'
down_revision = '0010'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('devices', sa.Column('vendor', sa.String(length=20), nullable=False, server_default='zk'))
    op.add_column('devices', sa.Column('username', sa.String(length=64), nullable=False, server_default=''))
    op.add_column('devices', sa.Column('use_https', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('devices', sa.Column('login_rejected', sa.Boolean(), nullable=False, server_default=sa.false()))
    op.add_column('devices', sa.Column('face_count', sa.Integer(), nullable=True))


def downgrade() -> None:
    for name in ('face_count', 'login_rejected', 'use_https', 'username', 'vendor'):
        op.drop_column('devices', name)
