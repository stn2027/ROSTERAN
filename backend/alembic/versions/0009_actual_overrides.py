"""actual_overrides: koreksi jadwal aktual (rencana tetap utuh)

Revision ID: 0009
Revises: 0008
Create Date: 2026-11-24 20:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0009'
down_revision = '0008'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        'actual_overrides',
        sa.Column('id', sa.Integer(), primary_key=True),
        sa.Column('employee_id', sa.Integer(), sa.ForeignKey('employees.id', ondelete='CASCADE'), nullable=False),
        sa.Column('date', sa.Date(), nullable=False),
        sa.Column('shift_id', sa.Integer(), sa.ForeignKey('shifts.id'), nullable=True),
        sa.Column('off_code', sa.String(length=4), nullable=True),
        sa.Column('notes', sa.Text(), nullable=False, server_default=''),
        sa.Column('created_by', sa.Integer(), sa.ForeignKey('app_users.id'), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint('employee_id', 'date', name='uq_actual_emp_date'),
    )
    op.create_index('ix_actual_overrides_date', 'actual_overrides', ['date'])


def downgrade() -> None:
    op.drop_index('ix_actual_overrides_date', table_name='actual_overrides')
    op.drop_table('actual_overrides')
