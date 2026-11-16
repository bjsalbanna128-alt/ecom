# 商品，订单，评价的schemas，放进同一个文件
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, field_serializer
from datetime import datetime


class ProductItem(BaseModel):
    """商品只读模型"""

    id: int
    name: str
    category: str
    price: Decimal
    stock: int
    shelf_status: str
    review_status: str
    create_time: datetime | None = None

    # 从 ORM 对象转为 pydantic 模型，要配置 model_config
    model_config = ConfigDict(from_attributes=True)

    # 这个不写也行
    @field_serializer("price")
    def _serialize_price(self, v: Decimal) -> float:
        return float(v)

    @field_serializer("create_time")
    def _serialize_create_time(self, v: datetime | None) -> str | None:
        return v.strftime("%Y-%m-%d %H:%M:%S") if v else None


class OrderItem(BaseModel):
    """订单只读模型"""

    id: int
    order_no: str
    product_id: int
    product_name: str | None = None
    buyer_name: str
    quantity: int
    amount: Decimal
    status: str
    create_time: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("amount")
    def _serialize_amount(self, v: Decimal) -> float:
        return float(v)

    @field_serializer("create_time")
    def _serialize_create_time(self, v: datetime | None) -> str | None:
        return v.strftime("%Y-%m-%d %H:%M:%S") if v else None


class ReviewItem(BaseModel):
    """评价只读模型"""

    id: int
    product_id: int
    product_name: str | None = None
    order_id: int | None = None
    rating: int
    content: str
    img: str | None = None
    create_time: datetime | None = None

    model_config = ConfigDict(from_attributes=True)

    @field_serializer("create_time")
    def _serialize_create_time(self, v: datetime | None) -> str | None:
        return v.strftime("%Y-%m-%d %H:%M:%S") if v else None
