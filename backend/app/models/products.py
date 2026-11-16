from decimal import Decimal
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Text, Integer, Numeric
from app.database import Base


class Products(Base):
    __tablename__ = "products"
    __table_args__ = {"comment": "产品信息表"}

    name: Mapped[str] = mapped_column(String(100), comment="商品名称", nullable=False)
    category: Mapped[str] = mapped_column(String(50), comment="类目", nullable=False)
    description: Mapped[str] = mapped_column(Text, comment="商品描述", nullable=False)
    price: Mapped[Decimal] = mapped_column(
        Numeric(10, 2), comment="售价", nullable=False
    )
    stock: Mapped[int] = mapped_column(
        Integer, comment="库存数量", nullable=False, server_default="0"
    )
    # on sale = 上架  / off sale = 下架
    shelf_status: Mapped[str] = mapped_column(
        String(20), comment="上下架状态", nullable=False, server_default="on_sale"
    )
    # normal = 正常    /   pending review = 待人工复核
    review_status: Mapped[str] = mapped_column(
        String(20), comment="人工复核状态", nullable=False, server_default="normal"
    )
