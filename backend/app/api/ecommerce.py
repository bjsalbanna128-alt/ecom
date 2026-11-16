# 包含了产品，评价，订单的API接口

from typing import (
    Annotated,
)  # 它是 Python 标准库 typing 里的工具，给一个「类型」挂上附加信息(元数据),但不改变类型本身。
from fastapi import APIRouter, Depends, Query
from app.dependencies.auth import get_current_user
from app.models.user import User
from sqlalchemy.orm import Session
from app.database import get_db
from app.common.response import Response
from app.services import ecommerce_service
from app.services.ecommerce_service import list_products

router = APIRouter(prefix="/ecommerce", tags=["产品相关的API接口"])


@router.get("/products")
def get_products(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keywords: str | None = None,
):
    page_res = ecommerce_service.list_products(db, page, page_size, keywords)
    return Response.success(data=page_res)


@router.get("/orders")
def get_orders(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keywords: str | None = None,
):
    page_res = ecommerce_service.list_orders(db, page, page_size, keywords)
    return Response.success(data=page_res)


@router.get("/reviews")
def get_reviews(
    _user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 10,
    keywords: str | None = None,
):
    page_res = ecommerce_service.list_reviews(db, page, page_size, keywords)
    return Response.success(data=page_res)
