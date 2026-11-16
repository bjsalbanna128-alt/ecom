# 补充知识：同样一次查库，三种写法怎么选

> 项目：ai-scaffold
> 环境：SQLAlchemy 2.0.41 + PyMySQL 1.1.1 + MySQL 8
> 起点：`ecommerce_service.py` 用 ORM 写，`semantic_service.py` 用裸 SQL 写。同样在查库，两种写法。**到底差在哪、什么时候用哪个、为什么？**

---

## 0. 一句话总纲

**三者最终都变成「一段 SQL 文本 + 参数」，交给同一个驱动发出去。**

ORM 不是"另一种查库方式"，它是**一个替你写 SQL 的翻译器**。所以真正要问的不是"哪个更高级"，而是——

> **"这段 SQL，我想自己写，还是想让 SQLAlchemy 替我写？"**

---

## 1. 先看清家底：一共三种写法，项目里出现了两种

| # | 写法 | 长什么样 | 项目里用了吗 |
| --- | --- | --- | --- |
| 1 | **1.x 风格 Query API** | `db.query(Products).filter(...)` | 全项目在用（`ecommerce_service` / `user_service` / `auth_service` / `dependencies/auth`） |
| 2 | **2.0 风格 select()** | `db.execute(select(Products).where(...))` | 没用过 |
| 3 | **裸 SQL** | `db.execute(text("SELECT ..."))` | `semantic_service` / `nl2sql_service` |

**实测：第 1 种和第 2 种生成的 SQL 一字不差。**

```
① db.query(Products).filter(...).order_by(...).offset(0).limit(10)
   -> SELECT products.id, products.name, ... FROM products WHERE ... ORDER BY ... LIMIT 0, 10

③ db.execute(select(Products).where(...).order_by(...).offset(0).limit(10))
   -> SELECT products.id, products.name, ... FROM products WHERE ... ORDER BY ... LIMIT 0, 10
      ↑ 完全一样
```

区别只在"你怎么把它写出来"。`query()` 是 SQLAlchemy 1.x 留下的 API，2.0 里官方推荐 `select()`，并给 `query()` 标了 **legacy**（能用、仍维护，但新代码不这么写）。

> **知道这个的意义**：以后看教程、看别人代码，见到 `select(...)` 别以为是别的东西——它就是同一个 ORM 的新写法。项目里不急着改，但别只知道一种。

---

## 2. 实现细节逐条比（重点）

### 2.1 构建查询：**一个惰性，一个立即执行**

这是最容易踩的一处不对称，实测出来的：

```
① 构造 db.query(Demo).filter(...).order_by(...)
   -> 发出 0 条 SQL        <- 只是"记下条件"，根本没查库
   -> 返回类型: Query

② 构造 db.execute(text("SELECT * FROM demo WHERE ..."))
   -> 发出 1 条 SQL        <- ★ SQL 在"调用 execute 的那一刻"就发出去了
   -> 返回类型: CursorResult
```

**逐步骤实测（更好懂）：**

```
A. ORM 这条路
  q  = db.query(Demo).order_by(...)     发出 0 条
  q2 = q.offset(0).limit(10)            发出 0 条
  items = q2.all()                      发出 1 条   <- ★ SQL 全部发生在这一步

B. 裸 SQL 这条路
  res  = db.execute(text(...))          发出 1 条   <- ★ SQL 在这里就发出去了
  m    = res.mappings()                 发出 1 条
  rows = m.all()                        发出 1 条   <- 没有再发 SQL
```

**两条路的最关键差别：**

| | `.all()` 干了什么 |
| --- | --- |
| ORM 的 `.all()` | **生成 SQL + 发给数据库 + 取回所有行 + 组装成 ORM 对象**——四件事全在这一步 |
| 裸 SQL 的 `.all()` | **只是把已经拿到的结果物化成 list**——SQL 早在 `db.execute(...)` 就发了 |

也就是说：**同样是 `.all()`，一个既是"执行"又是"取行"；另一个只是"取行"。**

> 补充一层（容易被忽略）：**行是什么时候从数据库搬到客户端的？**
>
> pymysql 的**默认游标是缓冲式**的——`db.execute()` 那一刻，结果集就已经全部读进客户端内存了（源码里是 `self._rows = result.rows`）。所以 `.all()` / `.mappings()` 都是纯本地操作，不碰网络。
>
> **例外**：如果换成 `SSCursor`（服务端游标，不缓冲），`.all()` 才会触发真正的网络取行。**所以"取行时机"取决于游标类型，不取决于 SQLAlchemy 的写法。** 本项目用的是默认游标。

**这个差别有两个实际后果：**

**① 出错时报在哪一行不一样。** 故意用一个不存在的表：

```
ORM    : db.query(...).filter(...)          <- 不报错，只是记下条件
         items = q.all()                     <- ★ 错在这一行（表不存在）
裸 SQL : res = db.execute(text("..."))       <- ★ 错在这一行
         rows = res.mappings().all()         <- 根本没机会执行
```

**看 traceback 时要心里有数**——同一个数据库错误，两种写法的出错行号差了整整几行。

**② 判断点**：`db.execute(...)` 是"**立即执行**"。所以**不要以为把 `db.execute()` 放进 `if` 后面就能省掉查询**——写在哪个分支里，哪个分支就会查。

### 2.2 终结方法：`.all()` / `.first()` / `.count()` 各干什么

实测（用 `before_cursor_execute` 事件数出来的）：

| 调用 | 发出的 SQL | 返回类型 |
| --- | --- | --- |
| `.all()` | `SELECT demo.id AS demo_id, demo.name AS demo_name FROM demo` | `list` |
| `.first()` | `... FROM demo LIMIT ? OFFSET ?`，params = `(1, 0)` | **单个 ORM 对象**（没有则 `None`） |
| `.count()` | `SELECT count(*) AS count_1 FROM (SELECT ...) AS anon_1` | `int` |

### 2.3 生成的 SQL 里三个值得注意的实现细节

**① ORM 会给每一列起别名**

```sql
SELECT demo.id AS demo_id, demo.name AS demo_name FROM demo
                └───┬───┘          └────┬────┘
              别名：表名_列名         别名
```

**为什么要别名？** 因为 ORM 要把"结果集的第几列"映射回"对象的哪个属性"。有了唯一别名，即使联表出现同名列也不会串。**这是 ORM 必须付的代价**——SQL 会比手写的长。

**② `.first()` 是参数化的 `LIMIT ? OFFSET ?`，不是 `LIMIT 1`**

params = `(1, 0)`。SQLAlchemy 连 LIMIT 都用参数绑定，而不是拼字面量。

**③ `.count()` 总是包一层子查询**

实测四种情况**全部**包子查询：

| 场景 | 生成的 SQL |
| --- | --- |
| 无过滤 | `SELECT count(*) FROM (SELECT demo.id, demo.name FROM demo) AS anon_1` |
| 有过滤 | `SELECT count(*) FROM (SELECT ... WHERE ...) AS anon_1` |
| 有 limit | `SELECT count(*) FROM (SELECT ... LIMIT ...) AS anon_1` |
| 带 limit 的过滤 | `SELECT count(*) FROM (SELECT ... WHERE ... LIMIT ...) AS anon_1` |

**手写的更优版本应该是：**

```sql
SELECT count(*) FROM demo WHERE name = ?      -- 一行，无需子查询
```

**判断点：ORM 生成的 SQL 不一定是最优的。** 它为了保证"任何写法都得到正确结果"，选了保守策略（包一层总不会错）。**平时无所谓**（数据库优化器多半能把子查询展平），**但如果你在排查慢查询、看到一片 `FROM (SELECT ...) AS anon_1`，你要知道那是谁生成的。**

### 2.4 结果形态：ORM 对象 vs 字典

```
ORM 结果:  demo 对象       取字段: obj.name   -> '键盘'
裸 SQL 结果: RowMapping      取字段: row['name'] -> '键盘'
```

**裸 SQL 这条链的分层要记住**（容易看晕）：

```
db.execute(text(...))          -> CursorResult      （游标结果，按位置/名字取行）
    .mappings()                -> MappingResult     （声明"我要"列名->值"的映射形态）
    .all()                     -> list[RowMapping]  （真的取行）
```

`RowMapping` 用起来像字典（`row["name"]`），**但它不是 dict**——是只读的映射视图。

**这个形态差别决定了下游怎么写：**

| | 下游接什么 |
| --- | --- |
| ORM 对象 | 直接喂 Pydantic：`ProductItem.model_validate(item)`（配合 `from_attributes=True`） |
| RowMapping | 直接当字典用：`f"商品：{row['name']}；类目：{row['category']}"` |

### 2.5 参数化：占位符 vs 字面量，以及注入实测

先看两种写法生成的 SQL 差别：

| 写法 | SQL 文本 | params |
| --- | --- | --- |
| `db.query(Demo).filter(Demo.name == "键盘")` | `... WHERE demo.name = ?` | `('键盘',)` |
| `text("... WHERE name = :n"), {"n": "键盘"}` | `... WHERE name = ?` | `('键盘',)` |
| `text("... WHERE name = '键盘'")` | `... WHERE name = '键盘'` | `()` |

**前两种是"参数化"**——SQL 文本里留一个占位符，值单独传。数据库先编译 SQL 结构，再把值填进去。**值永远只是值，不会被当成 SQL 语法解析。**

**第三种是"字面量"**——值直接写在 SQL 文本里。

> （占位符长什么样随**驱动**变：SQLite 是 `?`，PyMySQL 是 `%s`。**不随 SQLAlchemy 的写法变。**）

**为什么这个差别致命——注入实测：**

同一段恶意输入 `' OR '1'='1`，库里真实数据是 `['键盘', '鼠标', '显示器']`：

| 写法 | 查到几行 | 判定 |
| --- | --- | --- |
| **ORM**：`filter(Demo.name == evil)` | **0 行** | 安全 |
| **text 拼字符串**：`text(f"... WHERE name = '{evil}'")` | **3 行** | **★ 被注入，全表都被查出来了** |
| **text 参数绑定**：`text("... = :n"), {"n": evil}` | **0 行** | 安全 |

被注入那条实际发出的 SQL 是：

```sql
SELECT * FROM demo WHERE name = '' OR '1'='1'
                                    └────┬────┘
                          引号被"闭合"了，后半段成了永远为真的条件
```

**核心结论：**

- **ORM 的 `filter(Model.field == value)` 是自动参数化的**——这是 ORM 白送的安全保障，也是它最值钱的地方之一
- **`text()` 本身不自带保护**，它只是"把字符串交出去"。要安全，**必须自己写 `:name` 参数绑定**
- **它们的参数化能力是一样的**，差别只在"是自动还是手动"

### 2.6 条件按需追加（ORM 最大的主场）

对比同一个需求——"有关键词就加模糊筛选"：

**ORM 写法：**

```python
query = db.query(Products)
if keywords:
    query = query.filter(or_(Products.name.ilike(f"%{keywords}%"), ...))
total = query.count()
items = query.order_by(...).offset(...).limit(...).all()
```

**裸 SQL 写法：**

```python
sql = "SELECT * FROM products"
if keywords:
    sql += f" WHERE name LIKE '%{keywords}%' OR category LIKE '%{keywords}%'"
sql += " ORDER BY id DESC LIMIT %s, %s"
```

第二个版本看着还行？**条件一多就崩**。再加价格区间、上架状态、时间范围，SQL 会被拆成好几段字符串拼起来，`AND` / `OR` / `WHERE` 还是 `AND` 的位置全靠人脑记——**这是 bug 的温床，也是注入的经典入口**。

**判断点：只要"条件会随参数增减"，就是 ORM 的主场。**

### 2.7 字段控制

- `db.query(Products)` 默认**取全部字段**（实测编译出的 SQL 里 10 个列全在）。想少取要显式写 `db.query(Products.id, Products.name)`
- 裸 SQL **是你写几个取几个**

**看起来裸 SQL 更精确？其实不一定。** 因为 ORM 那边通常是"顺手把整个对象拿来"，多取几列的代价远小于"自己维护 SQL"。**只有真的因为列多而慢（比如有 TEXT/BLOB 大字段），才值得去控制。**

### 2.8 改名、重构、静态检查

| | ORM | 裸 SQL |
| --- | --- | --- |
| 字段名写错，什么时候发现 | **运行时**（跑到那行 SQL 才报错） | **运行时** |
| 改字段名能不能全局搜到 | 能（`Products.name` 是代码，搜得到） | 不能（藏在字符串里） |
| IDE 跳转/补全 | 支持 | 不支持 |
| 换数据库 | ORM 生成的 SQL 跟着方言变 | 手写的 MySQL SQL 换到 PostgreSQL 可能跑不了 |

> **注意第一行：两者都是运行时才发现。** ORM 并不会在写代码时拦住写错的字段名——IDE 能提示是 **Pylance 静态分析的功劳，不是 SQLAlchemy 的**。别把这份功劳记错账。

---

## 3. 逐条对照总表

| 维度 | ORM（`db.query` / `select()`） | 裸 SQL（`db.execute(text())`） |
| --- | --- | --- |
| 你写什么 | Python 表达式（对象 + 属性） | SQL 文本 |
| 谁生成 SQL | SQLAlchemy | 你 |
| 构建阶段 | **惰性**（不查库） | **立即执行** |
| 结果类型 | ORM 对象 / 元组 | `RowMapping` |
| 下游最顺的用法 | 喂 Pydantic（`from_attributes`） | 当字典取值 |
| 参数化 | **自动** | 要自己写 `:name` |
| 条件按需追加 | 天然支持（`query = query.filter(...)`） | 要拼字符串（危险） |
| 字段控制 | 默认全字段，要显式才少取 | 写几个取几个 |
| 生成的 SQL 长度 | 偏长（列有别名） | 就是人写的 |
| 生成的 SQL 是否最优 | 不一定（`count()` 总包子查询） | 你说了算 |
| 复杂查询（多表 join / 窗口函数 / 聚合） | 能表达，但有时别扭 | 想怎么写怎么写 |
| 改字段名可搜到 | 能 | 不能 |
| 换数据库方言 | 自动适配 | 手写 SQL 可能不兼容 |

---

## 4. 怎么选：决策清单

### 倾向 ORM 的信号（满足 2 条以上）

1. **条件会变**（有 `if` 决定加不加 where）
2. **要分页**（count + offset + limit）
3. **结果要变成 API 响应**（Pydantic 序列化）
4. **这段代码会被反复改**
5. **表结构还在演进**（改字段名要能搜到）

### 倾向裸 SQL 的信号（满足 2 条以上）

1. **查询本身复杂**（多表 join / 窗口函数 / 聚合），ORM 表达起来别扭
2. **一次性或低频任务**（重建索引 / 导出 / 报表 / 修数据）
3. **结果不直接给人看**，是喂给别的程序
4. **只要少数字段**，不需要"对象"
5. **你手上已有调好的 SQL**（从 Navicat 里直接贴出来）

### 一句话判据

> **"这段查询，是要长期演进的业务流程，还是一次性的取数动作？"**
> 前者 → ORM；后者 → 裸 SQL。

### 一条补充

**不管选哪个，遇到复杂查询都别硬用 ORM。** SQLAlchemy 允许混着来——同一个 Session 里两种都能跑。别因为"项目统一用 ORM"，就把一个五表 join 硬写成链式调用。那时候错的不是 ORM，是你非要用它。

---

## 5. 回到项目：两处为什么各自对

| | `ecommerce_service` | `semantic_service` |
| --- | --- | --- |
| 谁调用 | **每次前端请求** | 重建索引时（低频） |
| 条件 | `if keywords:` **运行时决定加不加** | **写死，无条件** |
| 分页 | **要**（count + offset + limit） | **不要**（全量） |
| 结果去向 | → Pydantic → JSON → **前端表格** | → 拼文本 → **embedding API** |
| 字段 | 前端要展示的（宁可多取） | 只要 3-4 个 |
| 这段代码会常改吗 | **会**（条件只会越来越多） | **基本不改** |

**两边都选对了，原因是同一个：需求形状不同。**

再补一个有意思的对照：`ecommerce_service.list_orders` 里也做了**联表**，用的是 ORM 的 `.outerjoin()` + `for order, product_name in rows` 解包；而 `semantic_service` 里那条 reviews 的联表用的是裸 SQL。**同一个"联表取商品名"的需求，两处用了两种写法，也都对**——因为前者要出 API（对象），后者要喂模型（字符串）。

---

## 6. 混用时要小心的两个坑

### 坑 1：`text()` 不绑定参数 = 注入

```python
# 不推荐：值直接进 SQL 文本
db.execute(text(f"SELECT * FROM products WHERE name = '{name}'"))

# 推荐：参数绑定
db.execute(text("SELECT * FROM products WHERE name = :name"), {"name": name})
```

`semantic_service` 现在是**硬编码 SQL**（没有用户输入进来），安全。**但一旦要放进用户输入，必须换成 `:name` 绑定。**

### 坑 2：两个 service 连的不是同一个库

| | 用的 session | 连的库 |
| --- | --- | --- |
| `ecommerce_service` / `user_service` / `auth_service` | `get_db` → `SessionLocal` | `DATABASE_URL`（主库） |
| `semantic_service` / `nl2sql_service` | `QuerySessionLocal` | `QUERY_DATABASE_URL`（只读库） |

**这是两个独立的连接，不能混在一个事务里**（没法"这边写完那边读"）。

**而且如果 `QUERY_DATABASE_URL` 指向的是从库，会有主从延迟**——刚在主库加的商品，重建索引时可能还读不到。**这不是代码错，是数据新鲜度的问题**，但要知道它存在。

---

## 7. 判断点汇总

1. **ORM 是"替你写 SQL 的翻译器"，不是"另一种查库方式"。** 看到两处写法不同，先问"谁在写这段 SQL"，而不是"哪个更高级"。
2. **`db.query()` 惰性，`db.execute()` 立即执行。** 这个不对称会影响你把查询放在哪个分支里。
3. **`filter(Model.field == value)` 自动参数化，`text()` 不会。** 用 `text()` 时**必须**自己写 `:name`——这是三条写法里唯一需要你操心安全的一条。
4. **ORM 生成的 SQL 不一定最优**（`count()` 总包子查询、每列都带别名）。排查慢查询时，要知道那些 `FROM (SELECT ...) AS anon_1` 是谁造的。
5. **"条件会变 + 要分页 + 要出 API" → ORM；"复杂 join + 一次性 + 只要几个值" → 裸 SQL。**
6. **复杂查询别硬用 ORM。** 混着用是被允许的，而且往往更清晰。
7. **字段名写错，两种写法都是运行时才发现。** IDE 能提示是静态分析的功劳，不是 SQLAlchemy 的。

---

## 附：怎么自己验证这些

**看 ORM 到底生成了什么 SQL**（不用连库）：

```python
from sqlalchemy.dialects import mysql
stmt = db.query(Products).filter(...).statement
print(stmt.compile(dialect=mysql.dialect(), compile_kwargs={"literal_binds": True}))
# 注意：literal_binds 下 % 会显示成 %%，那是渲染转义，真实 SQL 里是一个 %
```

**数"到底发了几条 SQL"**（验证惰性/立即执行）：

```python
from sqlalchemy import event

sql_log = []
@event.listens_for(engine, "before_cursor_execute")
def _log(conn, cursor, statement, parameters, context, executemany):
    sql_log.append((statement, parameters))

# 之后任何查询都会记进 sql_log，能同时看到 SQL 文本和参数
```

**这个手法在排查"为什么发了 N 条 SQL"（N+1 查询）时特别有用。**
