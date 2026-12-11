"""Customer order routes: checkout and order history. The cart itself lives in the browser."""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role
from app.models import Order, User, UserRole
from app.schemas import CheckoutIn, OrderOut
from app.serializers import order_out
from app.services.orders import checkout

router = APIRouter(prefix="/api/orders", tags=["orders"])
customer_only = require_role(UserRole.customer)


@router.post("/checkout", response_model=OrderOut, status_code=201)
def place_order(body: CheckoutIn, user: User = Depends(customer_only), db: Session = Depends(get_db)):
    """Validates stock, splits the order by vendor and creates payment + commissions in one transaction."""
    return order_out(checkout(db, user, body))


@router.get("/me", response_model=list[OrderOut])
def my_orders(user: User = Depends(customer_only), db: Session = Depends(get_db)):
    orders = db.scalars(select(Order).where(Order.customer_id == user.id).order_by(Order.created_at.desc(),
                                                                                   Order.id.desc())).all()
    return [order_out(o) for o in orders]
