import json
import logging
from sqlalchemy import text, bindparam
from app.database import QuerySessionLocal, query_engine
from app.config import BASE_DIR, settings
from app.services import embedding_service
from math import sqrt

# logging.basicConfig(
#     level=logging.INFO,
#     format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
#     datefmt="%Y-%m-%d %H:%M:%S",
# )

Logger = logging.getLogger(__name__)


INDEX_PATH = BASE_DIR / "data" / "semantic_index.json"
BATCH_SIZE = 16  # 每批处理的文字的长度
TOP_K = 5


# 建立.json格式的向量数据库
def rebuild_index() -> int:
    """读取商品和评价的数据，返回索引的记录的数量"""
    if query_engine is None:
        raise ValueError("请先配置数据库只读查询链接")
    with QuerySessionLocal() as db:
        products = (
            db.execute(  # execute 只做"发送SQL + 拿到游标"这一步
                text(
                    "SELECT id, name, category, description, price from  products ORDER BY id ASC"
                )
            )
            .mappings()  # 将结果行的访问方式切换为"字典映射"模式
            .all()  # 遍历整个结果集，将所有行收集为一个 Python 列表 返回。
        )
        reviews = (
            db.execute(
                text(
                    "SELECT r.id, p.name, r.content from reviews r join products p on r.product_id = p.id ORDER BY r.id ASC"
                )
            )
            .mappings()
            .all()
        )

        documents = []
        for product in products:
            documents.append(
                {
                    "kind": "product",
                    "id": product["id"],
                    "text": f"商品：{product['name']}；类目：{product['category']}；描述：{product['description']}",
                }
            )
        for review in reviews:
            documents.append(
                {
                    "kind": "review",
                    "id": review["id"],
                    "text": f"商品：{review['name']}；评价{review['content']}",
                }
            )

        if not documents:
            raise ValueError("没有可建立索引的商品或评论")
        records = []

        for start in range(0, len(documents), BATCH_SIZE):
            batch_texts = documents[
                start : start + BATCH_SIZE
            ]  # 相当于 documents[0, 16]  ->  documents[17, 32] ..
            # 对一批文本进行向量化处理
            vectors = embedding_service.embed_texts(
                [item["text"] for item in batch_texts]
            )
            for item, vector in zip(batch_texts, vectors):
                records.append(
                    {"kind": item["kind"], "id": item["id"], "vector": vector}
                )
            # Logger.info("本次处理： %d 条", len(vectors))

        # 把要落盘的所有东西装进一个字典，准备整体序列化成 JSON。
        payload = {
            "model": settings.EMBEDDING_MODEL,
            "base_url": settings.EMBEDDING_BASE_URL,
            "records": records,
        }

        # 创建父级的data目录  exist_ok=True 的作用：让这行变成幂等操作。
        INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)

        # 使用write-to-temp-then-rename（先写影子文件，再一次性顶替）
        # 把 semantic_index.json 的后缀 .json 换成 .tmp，得到 semantic_index.tmp。
        # with_suffix 是 pathlib.Path 的方法，作用是替换最后一个后缀。
        temporary = INDEX_PATH.with_suffix(".tmp")
        # 写
        temporary.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        # semantic_index.tmp 改名/移动成 semantic_index.json，目标已存在则直接覆盖。
        temporary.replace(INDEX_PATH)
        # 返回落盘的记录条数，对应函数文档里那句"返回索引的记录的数量"。
        return len(records)


# 余弦相似度搜索
def cosine_similarity(left: list[float], right: list[float]) -> float:
    """接收2个同维度的向量，返回余弦相似度"""
    # cos(a, b) = (a · b) / (|a| × |b|)
    #      = (Σ aᵢ·bᵢ) / (√(Σ aᵢ²) × √(Σ bᵢ²))
    # 参数的 left / right 是来自同一个向量模型的2个等长的浮点向量列表，返回的值介于 -1 和 1之间，越接近1表示越相近
    if not left or len(left) != len(right):
        raise ValueError("向量维度不一致，请重建索引")
    # 把两个相同位置的向量数进行 两两配对  相乘之后再累加求和  得到点积
    dot = sum(a * b for a, b in zip(left, right))
    left_length = sqrt(sum(value * value for value in left))
    right_length = sqrt(sum(value * value for value in right))
    if left_length == 0 or right_length == 0:
        raise ValueError("向量的长度不能为0")
    return dot / (left_length * right_length)


# 采用暴力搜索返回余弦相似度分数然后从高到低排序
def search_ids(question: str, kind: str) -> list[dict]:
    """按问题和检索的类型，返回相似度降序排序最高的候选ID和分数"""
    # [{"id": 1, "score": 0.81}, {"id": 3, "score": 0.71}]
    if kind not in {"product", "review"}:
        raise ValueError("检索类型只支持商品和评价")
    question = question.strip()
    if not question:
        raise ValueError("检索问题不能为空")
    if not INDEX_PATH.exists():
        raise ValueError("索引文件不存在，请先执行索引重建操作")
    payload = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
    if (
        payload["model"] != settings.EMBEDDING_MODEL
        or payload["base_url"] != settings.EMBEDDING_BASE_URL
    ):
        raise ValueError("向量模型ID或服务地址已变更，请重建索引")
    candidates = [item for item in payload["records"] if item["kind"] == kind]
    if not candidates:
        return []
    vector = embedding_service.embed_texts([question])[0]
    hits = []
    for item in candidates:
        hits.append(
            {"id": item["id"], "score": cosine_similarity(vector, item["vector"])}
        )
    hits.sort(key=lambda item: item["score"], reverse=True)
    return hits[:TOP_K]


# 两条回查 SQL 固定不变，用 :ids 占位符接收候选 ID 列表；占位符由 SQLAlchemy 绑定，不做字符串拼接。
DETAIL_SQL = {
    # 商品：名称、类目、描述与价格。
    "product": "SELECT id, name, category, description, price FROM products WHERE id IN :ids",
    # 评价：带上所属商品名，便于阅读原文时判断评价对象。
    "review": (
        "SELECT r.id, r.product_id, p.name AS product_name, r.rating, r.content "
        "FROM reviews AS r JOIN products AS p ON p.id = r.product_id WHERE r.id IN :ids"
    ),
}


def search_records(question: str, kind: str) -> list[dict]:
    """检索候选 ID，回查原始记录，按相似度顺序返回展示数据。"""
    # 未配置只读连接时无法回查原文，先提示配置，避免继续检索。
    if query_engine is None:
        raise ValueError("请先配置 QUERY_DATABASE_URL")
    hits = search_ids(question, kind)
    if not hits:
        return []  # 没有候选就不必连接数据库。
    # expanding=True 让 IN 按列表长度生成对应个数的占位符，列表内容以参数方式绑定。
    statement = text(DETAIL_SQL[kind]).bindparams(bindparam("ids", expanding=True))
    with QuerySessionLocal() as db:
        # db.execute 的第二个参数提供占位符的值，即候选 ID 列表。
        result = db.execute(statement, {"ids": [item["id"] for item in hits]})
        # 转成 {id: 整行字典}，便于下面按 hits 的顺序取用。
        records = {row["id"]: dict(row) for row in result.mappings().all()}
    rows = []
    # IN 不保证返回顺序，按 hits 的排序逐条取回记录。
    for hit in hits:
        row = records.get(hit["id"])
        if row is not None:  # 记录可能已被删除，库中查不到就跳过。
            row["similarity"] = round(
                hit["score"], 4
            )  # 展示保留四位小数，排序用原分数。
            rows.append(row)
    Logger.info("成功触发向量检索")
    return rows
