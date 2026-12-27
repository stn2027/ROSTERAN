"""holiday kind (LN libur nasional, CB cuti bersama, PK peringatan) + kalender nasional 2026-2027

Sumber: SKB 3 Menteri No. 1497/2/5 Tahun 2025 (2026) dan No. 1205/3/2 Tahun 2026 (2027), setneg.go.id.
Hari K3 Nasional 12 Januari (Kepmenaker KEP.245/MEN/1990), bukan hari libur.

Revision ID: 0007
Revises: 0006
Create Date: 2026-11-16 12:00:00
"""
from alembic import op
import sqlalchemy as sa


revision = '0007'
down_revision = '0006'
branch_labels = None
depends_on = None

DATA = [
    # 2026 libur nasional
    ('2026-01-01', 'LN', 'Tahun Baru 2026 Masehi'),
    ('2026-01-12', 'PK', 'Hari K3 Nasional (awal Bulan K3 12 Jan–12 Feb)'),
    ('2026-01-16', 'LN', 'Isra Mikraj Nabi Muhammad saw.'),
    ('2026-02-16', 'CB', 'Cuti bersama Tahun Baru Imlek'),
    ('2026-02-17', 'LN', 'Tahun Baru Imlek 2577 Kongzili'),
    ('2026-03-18', 'CB', 'Cuti bersama Hari Suci Nyepi'),
    ('2026-03-19', 'LN', 'Hari Suci Nyepi (Tahun Baru Saka 1948)'),
    ('2026-03-20', 'CB', 'Cuti bersama Idulfitri 1447 H'),
    ('2026-03-21', 'LN', 'Idulfitri 1447 H'),
    ('2026-03-22', 'LN', 'Idulfitri 1447 H'),
    ('2026-03-23', 'CB', 'Cuti bersama Idulfitri 1447 H'),
    ('2026-03-24', 'CB', 'Cuti bersama Idulfitri 1447 H'),
    ('2026-04-03', 'LN', 'Wafat Yesus Kristus'),
    ('2026-04-05', 'LN', 'Kebangkitan Yesus Kristus (Paskah)'),
    ('2026-05-01', 'LN', 'Hari Buruh Internasional'),
    ('2026-05-14', 'LN', 'Kenaikan Yesus Kristus'),
    ('2026-05-15', 'CB', 'Cuti bersama Kenaikan Yesus Kristus'),
    ('2026-05-27', 'LN', 'Iduladha 1447 H'),
    ('2026-05-28', 'CB', 'Cuti bersama Iduladha 1447 H'),
    ('2026-05-31', 'LN', 'Hari Raya Waisak 2570 BE'),
    ('2026-06-01', 'LN', 'Hari Lahir Pancasila'),
    ('2026-06-16', 'LN', '1 Muharam Tahun Baru Islam 1448 H'),
    ('2026-08-17', 'LN', 'Proklamasi Kemerdekaan RI'),
    ('2026-08-25', 'LN', 'Maulid Nabi Muhammad saw.'),
    ('2026-12-24', 'CB', 'Cuti bersama Kelahiran Yesus Kristus'),
    ('2026-12-25', 'LN', 'Kelahiran Yesus Kristus'),
    # 2027
    ('2027-01-01', 'LN', 'Tahun Baru 2027 Masehi'),
    ('2027-01-05', 'LN', 'Isra Mikraj Nabi Muhammad saw.'),
    ('2027-01-12', 'PK', 'Hari K3 Nasional (awal Bulan K3 12 Jan–12 Feb)'),
    ('2027-02-05', 'CB', 'Cuti bersama Tahun Baru Imlek'),
    ('2027-02-06', 'LN', 'Tahun Baru Imlek 2578 Kongzili'),
    ('2027-03-08', 'LN', 'Hari Suci Nyepi (Tahun Baru Saka 1949)'),
    ('2027-03-09', 'CB', 'Cuti bersama Idulfitri 1448 H'),
    ('2027-03-10', 'LN', 'Idulfitri 1448 H'),
    ('2027-03-11', 'LN', 'Idulfitri 1448 H'),
    ('2027-03-12', 'CB', 'Cuti bersama Idulfitri 1448 H'),
    ('2027-03-15', 'CB', 'Cuti bersama Idulfitri 1448 H'),
    ('2027-03-25', 'CB', 'Cuti bersama Wafat Yesus Kristus'),
    ('2027-03-26', 'LN', 'Wafat Yesus Kristus'),
    ('2027-03-28', 'LN', 'Kebangkitan Yesus Kristus (Paskah)'),
    ('2027-05-01', 'LN', 'Hari Buruh Internasional'),
    ('2027-05-06', 'LN', 'Kenaikan Yesus Kristus'),
    ('2027-05-17', 'LN', 'Iduladha 1448 H'),
    ('2027-05-18', 'CB', 'Cuti bersama Iduladha 1448 H'),
    ('2027-05-19', 'CB', 'Cuti bersama Waisak'),
    ('2027-05-20', 'LN', 'Hari Raya Waisak 2571 BE'),
    ('2027-06-01', 'LN', 'Hari Lahir Pancasila'),
    ('2027-06-06', 'LN', '1 Muharam Tahun Baru Islam 1449 H'),
    ('2027-08-15', 'LN', 'Maulid Nabi Muhammad saw.'),
    ('2027-08-17', 'LN', 'Proklamasi Kemerdekaan RI'),
    ('2027-12-24', 'CB', 'Cuti bersama Kelahiran Yesus Kristus'),
    ('2027-12-25', 'LN', 'Kelahiran Yesus Kristus'),
    ('2027-12-26', 'LN', 'Isra Mikraj Nabi Muhammad saw.'),
]


def upgrade() -> None:
    op.add_column('holidays', sa.Column('kind', sa.String(length=2), server_default='LN', nullable=False))
    conn = op.get_bind()
    existing = {str(r[0]) for r in conn.execute(sa.text('SELECT date FROM holidays'))}
    for d, k, n in DATA:
        if d not in existing:
            conn.execute(sa.text("INSERT INTO holidays (date, kind, name) VALUES (CAST(:d AS date), :k, :n)"),
                         {'d': d, 'k': k, 'n': n})


def downgrade() -> None:
    op.drop_column('holidays', 'kind')
