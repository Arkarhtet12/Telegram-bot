import os
from sqlmodel import SQLModel, create_engine, Session, select
from models import Order
from typing import List, Optional
from datetime import datetime

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///orders.db")
engine = create_engine(DATABASE_URL, echo=False, connect_args={"check_same_thread": False})

def init_db():
    SQLModel.metadata.create_all(engine)

def create_order(order_data: dict) -> Order:
    with Session(engine) as session:
        order = Order(**order_data)
        session.add(order)
        session.commit()
        session.refresh(order)
        return order

def get_order(order_id: int) -> Optional[Order]:
    with Session(engine) as session:
        statement = select(Order).where(Order.id == order_id)
        result = session.exec(statement).one_or_none()
        return result

def update_order_status(order_id: int, status: str, admin_id: Optional[int] = None) -> Optional[Order]:
    with Session(engine) as session:
        order = session.get(Order, order_id)
        if not order:
            return None
        order.status = status
        order.admin_id = admin_id
        order.updated_at = datetime.utcnow()
        session.add(order)
        session.commit()
        session.refresh(order)
        return order

def list_user_pending(user_id: int) -> List[Order]:
    with Session(engine) as session:
        statement = select(Order).where(Order.user_id == user_id, Order.status == "PENDING")
        return session.exec(statement).all()

def list_orders_for_admin(limit: int = 20):
    with Session(engine) as session:
        statement = select(Order).order_by(Order.created_at.desc()).limit(limit)
        return session.exec(statement).all()

