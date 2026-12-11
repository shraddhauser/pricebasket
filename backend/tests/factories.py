"""Small helpers that build marketplace test data."""

from decimal import Decimal

from app.models import Category, Inventory, Product, QuantityUnit


def make_category(db, name="Dairy") -> Category:
    cat = Category(name=name, slug=name.lower())
    db.add(cat)
    db.commit()
    return cat


def make_product(db, vendor_id: int, category_id: int, name: str, price: str, stock: int, mrp: str | None = None):
    product = Product(
        name=name,
        brand=name.split()[0],
        quantity_value=Decimal(1),
        quantity_unit=QuantityUnit.pcs,
        category_id=category_id,
        vendor_id=vendor_id,
        price=Decimal(price),
        mrp=Decimal(mrp or price),
    )
    product.inventory = Inventory(quantity=stock)
    db.add(product)
    db.commit()
    db.refresh(product)
    return product
