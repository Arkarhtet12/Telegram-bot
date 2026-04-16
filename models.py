from typing import Optional
from datetime import datetime
from sqlmodel import SQLModel, Field, create_engine, Session, select

class Order(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int
    username: Optional[str]
    mlbb_id: str
    package: str
    price: int
    status: str = "PENDING"  # PENDING, PAID, REJECTED, COMPLETED
    screenshot_file_id: Optional[str] = None
    admin_id: Optional[int] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)

