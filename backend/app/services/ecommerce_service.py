from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.common.response import PageResponse
from app.models.order import Orders
from app.models.products import Products
from app.models.review import Reviews
from app.schemas.ecommerce import OrderItem, ProductItem, ReviewItem


def list_products(
    db: Session, page: int, page_size: int, keywords: str | None = None
) -> PageResponse:
    """分页模糊查询商品列表"""
    # select * from products where name like '%关键词%' or category like '%关键词%';
    query = db.query(Products)  # ① 造起点

    if keywords:
        # 给查询对象追加筛选条件（此处不查库，只是“记下条件”）
        query = query.filter(  # ② 按需追加条件(必须接住新对象)
            or_(
                Products.name.ilike(f"%{keywords.strip()}%"),
                Products.category.ilike(f"%{keywords.strip()}%"),
            )
        )
        """
        or_:两个条件满足任一即可(名称或类目包含关键词)。
        ilike:不区分大小写的 LIKE。%关键词% 表示「包含」。
        等价 SQL:WHERE name LIKE '%x%' OR category LIKE '%x%'
        keywords 为 None 时整段跳过,不影响。
        """

    # 1. 先算总条数(不受分页影响),给前端算页码用
    total = query.count()  # ③ 用最终 query 去数

    # 2. 再按页取数据:offset=(page-1)*page_size, limit=page_size
    items = (
        query.order_by(
            Products.id.desc()
        )  # ① 排序 order_by：设置排序规则    Products：ORM对象  .id：id列  .desc()：列的排序方向:降序
        .offset((page - 1) * page_size)  # ②  跳过 【(第几页-1)×每页条数】 条
        .limit(page_size)  # ③ 最多取 N 行(limit = 上限)  也就是只取一页
        .all()  # ④ 真正执行 SQL,把结果作为一个列表返回
    )
    # items是个 Python 列表,里面装的是这一页的 ORM 对象。
    """
    为什么要排序?   数据库不写 ORDER BY 顺序不可靠,分页会出现重复和丢失;排序给出稳定唯一的基准,「第几页是哪几条」才确定
    为什么要跳过?   查询永远从第 1 条开始,不跳过的话每页都返回开头那几条;OFFSET (page-1)*page_size 才能让第 N 页从正确位置开始

    """

    # 3. ORM 对象 -> Pydantic 模型(触发 field_serializer 的格式化)
    return PageResponse(
        list=[ProductItem.model_validate(item) for item in items], total=total
    )
    # model_validate必须配合pydantic模型的model_config = ConfigDict(from_attributes=True)使用


def list_orders(
    db: Session, page: int, page_size: int, keywords: str | None = None
) -> PageResponse:
    """分页模糊查询订单列表（联表带出商品名）"""
    kw = keywords.strip() if keywords else ""

    # outerjoin 一次查出商品名，避免在循环中逐条查询
    """
    这里的query需要查询两张表
    db.query(Orders, Products.name)          # ① 我要 orders 的全部字段 + products 的 name 列
    .outerjoin(Products,                   # ② 把 products 表拼上来
             Orders.product_id == Products.id)  # ③ 拼接条件:订单的 product_id = 商品的 id
    """
    query = db.query(Orders, Products.name).outerjoin(
        Products, Orders.product_id == Products.id
    )

    if kw:
        query = query.filter(
            or_(
                Orders.order_no.ilike(f"%{kw}%"),
                Orders.buyer_name.ilike(f"%{kw}%"),
                Products.name.ilike(f"%{kw}%"),
            )
        )

    total = query.count()

    rows = (
        query.order_by(Orders.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    # 联表后 query(...) 里有多个"列"，造成 .all() 的返回类型从「ORM 对象列表」变成「元组(Row)列表」，从而逼出了解包循环。
    items = []
    for order, product_name in rows:
        item = OrderItem.model_validate(order)
        item.product_name = product_name
        items.append(item)

    return PageResponse(list=items, total=total)


def list_reviews(
    db: Session, page: int, page_size: int, keywords: str | None = None
) -> PageResponse:
    """分页模糊查询评价列表（联表带出商品名）"""
    kw = keywords.strip() if keywords else ""

    # outerjoin 一次查出商品名，避免在循环中逐条查询
    query = db.query(Reviews, Products.name).outerjoin(
        Products, Reviews.product_id == Products.id
    )

    if kw:
        query = query.filter(
            or_(
                Reviews.content.ilike(f"%{kw}%"),
                Products.name.ilike(f"%{kw}%"),
            )
        )

    total = query.count()

    rows = (
        query.order_by(Reviews.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    items = []
    for review, product_name in rows:
        item = ReviewItem.model_validate(review)
        item.product_name = product_name
        items.append(item)

    return PageResponse(list=items, total=total)
