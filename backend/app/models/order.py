from decimal import Decimal
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer, Numeric, ForeignKey
from app.database import Base


class Orders(Base):
    __tablename__ = "orders"
    __table_args__ = {"comment": "订单表"}

    order_no: Mapped[str] = mapped_column(
        String(32), comment="订单号", nullable=False, unique=True
    )
    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id"), comment="商品ID", nullable=False, index=True
    )
    buyer_name: Mapped[str] = mapped_column(
        String(50), comment="买家昵称", nullable=False
    )
    quantity: Mapped[int] = mapped_column(
        Integer, comment="购买数量", nullable=False, server_default="1"
    )
    amount: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), comment="实付金额", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(20),
        comment="订单状态：completed-已完成，pending-待付款，cancelled-已取消",
        nullable=False,
        server_default="completed",
    )
    # 外键(Foreign Key)= 一个「指向别的表主键」的列,用来保证数据不孤立、不越界
    # product_id: Mapped[int] = mapped_column(Integer, ForeignKey("products.id"), ...)
    # 意思是:orders.product_id 这个值,必须是 products 表里真实存在的 id。
