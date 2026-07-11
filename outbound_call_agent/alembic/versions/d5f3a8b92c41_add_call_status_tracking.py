"""add call status tracking

Revision ID: d5f3a8b92c41
Revises: ba761c1279bb
Create Date: 2025-10-13 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd5f3a8b92c41'
down_revision: Union[str, Sequence[str], None] = 'ba761c1279bb'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Add call tracking fields to contacts table
    op.add_column('contacts', sa.Column('call_status', sa.String(length=50), nullable=True, server_default='pending'))
    op.add_column('contacts', sa.Column('last_call_attempt', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('contacts', 'last_call_attempt')
    op.drop_column('contacts', 'call_status')
