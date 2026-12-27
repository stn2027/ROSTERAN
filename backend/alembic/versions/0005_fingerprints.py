"""fingerprints backup

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-14 22:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0005'
down_revision = '0004'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'fingerprints',
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('pin', sa.String(length=32), nullable=False),
        sa.Column('finger_index', sa.Integer(), nullable=False),
        sa.Column('template_enc', sa.LargeBinary(), nullable=False),
        sa.Column('template_sha256', sa.String(length=64), nullable=False),
        sa.Column('size', sa.Integer(), nullable=False),
        sa.Column('valid', sa.Integer(), nullable=False),
        sa.Column('source_device_id', sa.Integer(), nullable=True),
        sa.Column('source_device_sn', sa.String(length=64), nullable=True),
        sa.Column('captured_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('last_seen_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['source_device_id'], ['devices.id'], name='fk_fingerprints_source_device_id',
                                ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('pin', 'finger_index', name='uq_fingerprint_pin_finger'),
    )
    op.create_index('ix_fingerprints_pin', 'fingerprints', ['pin'])
    op.add_column('devices', sa.Column('last_fp_sync_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('devices', sa.Column('last_fp_count', sa.Integer(), nullable=True))
    op.add_column('devices', sa.Column('last_fp_error', sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column('devices', 'last_fp_error')
    op.drop_column('devices', 'last_fp_count')
    op.drop_column('devices', 'last_fp_sync_at')
    op.drop_index('ix_fingerprints_pin', table_name='fingerprints')
    op.drop_table('fingerprints')
