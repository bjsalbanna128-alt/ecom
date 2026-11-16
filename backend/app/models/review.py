from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String, Integer, Text, ForeignKey
from app.database import Base


class Reviews(Base):
    __tablename__ = "reviews"
    __table_args__ = {"comment": "评价表"}

    product_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("products.id"), comment="商品ID", nullable=False, index=True
    )
    order_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("orders.id"),
        comment="关联订单ID",
        nullable=True,
        index=True,
    )
    rating: Mapped[int] = mapped_column(Integer, comment="评分1-5", nullable=False)
    content: Mapped[str] = mapped_column(Text, comment="评价正文", nullable=False)
    img: Mapped[str | None] = mapped_column(
        String(255), comment="评价图片相对路径", nullable=True
    )
