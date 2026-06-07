import uuid
from datetime import datetime, timezone

from app.models.user import User, UserRole

from tests.factories.base import SQLModelFactory


class UserFactory(SQLModelFactory):
    @classmethod
    def build(cls, **overrides) -> User:
        suffix = uuid.uuid4().hex[:8]
        defaults = dict(
            id=uuid.uuid4(),
            email=f"user_{suffix}@example.com",
            username=f"user_{suffix}",
            hashed_password="$2b$12$hashedpasswordplaceholder",
            full_name="Test User",
            role=UserRole.STANDARD_USER,
            is_active=True,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        defaults.update(overrides)
        return User(**defaults)
