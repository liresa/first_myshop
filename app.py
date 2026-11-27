from flask import Flask, render_template_string, request, redirect, url_for, session
import sqlite3
import os

app = Flask(__name__)
app.secret_key = "dev-secret-key-change-me"  # 生产环境务必换掉

DB = "shop.db"


def get_db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with get_db() as conn:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sku TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                price REAL NOT NULL,
                stock INTEGER NOT NULL DEFAULT 0,
                description TEXT
            );
            CREATE TABLE IF NOT EXISTS order_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER NOT NULL,
                quantity INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            );
        """)
        # 插入几条演示商品（如果表是空的）
        cur = conn.execute("SELECT COUNT(*) FROM products")
        if cur.fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO products (sku, name, price, stock, description) VALUES (?, ?, ?, ?, ?)",
                [
                    ("MOU-001", "无线鼠标", 99.0, 50, "轻便无线鼠标，适合办公"),
                    ("KEY-001", "机械键盘", 299.0, 20, "青轴机械键盘，手感清脆"),
                    ("STA-001", "显示器支架", 159.0, 8, "可调节高度，承重 8kg"),
                ]
            )
        conn.commit()


# ---------- 页面模板 ----------
BASE = """
<!doctype html>
<html>
<head><title>简易商城</title></head>
<body>
  <nav>
    <a href="{{ url_for('index') }}">首页</a> |
    <a href="{{ url_for('cart') }}">购物车 ({{ cart_count }})</a> |
    <a href="{{ url_for('drafts') }}">订单草稿</a>
  </nav>
  <hr>
  {% block content %}{% endblock %}
</body>
</html>
"""

INDEX = BASE.replace("{% block content %}{% endblock %}", """
  <h2>商品列表</h2>
<form method="get" action="{{ url_for('index') }}">
    <input type="text" name="q" data-testid="search-input" placeholder="搜索商品..." value="{{ q }}">
    <button type="submit" data-testid="search-btn">搜索</button>
</form>
<ul>
    {% for p in products %}
      <li data-testid="product-item" data-sku="{{ p['sku'] }}">
        <a data-testid="product-link" href="{{ url_for('detail', product_id=p['id']) }}">{{ p['name'] }}</a>
        — ¥{{ p['price'] }}
        <span data-testid="product-sku">{{ p['sku'] }}</span>
        <form method="post" action="{{ url_for('add_to_cart', product_id=p['id']) }}" style="display:inline">
          <button type="submit" data-testid="add-to-cart-btn">加入购物车</button>
        </form>
      </li>
    {% else %}
      <li>没有找到商品</li>
    {% endfor %}
</ul>
""")

DETAIL = BASE.replace("{% block content %}{% endblock %}", """
 <h2 data-testid="product-name">{{ product['name'] }}</h2>
 <p>SKU：<span data-testid="product-sku">{{ product['sku'] }}</span></p>
 <p>价格：¥<span data-testid="product-price">{{ product['price'] }}</span></p>
 <p>库存：<span data-testid="product-stock">{{ product['stock'] }}</span></p>
 <p>描述：{{ product['description'] }}</p>
 <form method="post" action="{{ url_for('add_to_cart', product_id=product['id']) }}">
  数量：<input type="number" name="quantity" data-testid="qty-input" value="1" min="1">
  <button type="submit" data-testid="add-to-cart-btn">加入购物车</button>
 </form>
  <p><a href="{{ url_for('index') }}">返回商品列表</a></p>
""")

CART = BASE.replace("{% block content %}{% endblock %}", """
  <h2>购物车</h2>
  {% if cart_items %}
    <table border="1" cellpadding="6">
      <tr><th>商品</th><th>单价</th><th>数量</th><th>小计</th><th>操作</th></tr>
      {% for item in cart_items %}
      <tr>
        <td>{{ item.name }}</td>
        <td>¥{{ item.price }}</td>
        <td>
          <form method="post" action="{{ url_for('update_cart', product_id=item.id) }}" style="display:inline">
            <input type="number" name="quantity" value="{{ item.quantity }}" min="0" style="width:60px">
            <button type="submit">更新</button>
          </form>
        </td>
        <td>¥{{ "%.2f"|format(item.price * item.quantity) }}</td>
        <td>
          <form method="post" action="{{ url_for('remove_from_cart', product_id=item.id) }}" style="display:inline">
            <button type="submit">删除</button>
          </form>
        </td>
      </tr>
      {% endfor %}
    </table>
    <p><strong>合计：¥{{ "%.2f"|format(total) }}</strong></p>
    <form method="post" action="{{ url_for('create_draft') }}">
    <button type="submit" data-testid="create-draft-btn">从购物车创建订单草稿</button>
    </form>
  {% else %}
    <p>购物车是空的。</p>
  {% endif %}
""")

DRAFTS = BASE.replace("{% block content %}{% endblock %}", """
  <h2>订单草稿</h2>
  {% if drafts %}
    <ul>
      {% for d in drafts %}
        <li data-testid="draft-item">草稿 #{{ d.id }} — {{ d.name }} × {{ d.quantity }} — 状态：{{ d.status }} — 创建于 {{ d.created_at }}</li>
      {% endfor %}
    </ul>
  {% else %}
    <p>还没有订单草稿。</p>
  {% endif %}
  <p><a href="{{ url_for('cart') }}">返回购物车</a></p>
""")


# ---------- 辅助函数 ----------
def cart_data():
    """从 session 读取购物车，返回商品列表和合计"""
    cart = session.get("cart", {})  # {product_id_str: quantity}
    if not cart:
        return [], 0.0
    conn = get_db()
    items = []
    total = 0.0
    for pid_str, qty in cart.items():
        p = conn.execute("SELECT * FROM products WHERE id = ?", (int(pid_str),)).fetchone()
        if p:
            items.append({
                "id": p["id"],
                "name": p["name"],
                "price": p["price"],
                "quantity": qty,
            })
            total += p["price"] * qty
    conn.close()
    return items, round(total, 2)


def cart_count():
    return sum(session.get("cart", {}).values())


# 把 cart_count 注入所有模板
@app.context_processor
def inject_cart_count():
    return {"cart_count": cart_count()}


# ---------- 路由 ----------
@app.route("/")
def index():
    q = request.args.get("q", "").strip()
    conn = get_db()
    if q:
        products = conn.execute(
            "SELECT * FROM products WHERE name LIKE ? OR description LIKE ?",
            (f"%{q}%", f"%{q}%")
        ).fetchall()
    else:
        products = conn.execute("SELECT * FROM products").fetchall()
    conn.close()
    return render_template_string(INDEX, products=products, q=q)


@app.route("/product/<int:product_id>")
def detail(product_id):
    conn = get_db()
    product = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    conn.close()
    if not product:
        return "商品不存在", 404
    return render_template_string(DETAIL, product=product)


@app.route("/add-to-cart/<int:product_id>", methods=["POST"])
def add_to_cart(product_id):
    qty = int(request.form.get("quantity", 1))
    if qty < 1:
        qty = 1
    cart = session.get("cart", {})
    pid = str(product_id)
    cart[pid] = cart.get(pid, 0) + qty
    session["cart"] = cart
    return redirect(request.referrer or url_for("index"))


@app.route("/cart")
def cart():
    items, total = cart_data()
    return render_template_string(CART, cart_items=items, total=total)


@app.route("/cart/update/<int:product_id>", methods=["POST"])
def update_cart(product_id):
    qty = int(request.form.get("quantity", 0))
    cart = session.get("cart", {})
    pid = str(product_id)
    if qty <= 0:
        cart.pop(pid, None)
    else:
        cart[pid] = qty
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/cart/remove/<int:product_id>", methods=["POST"])
def remove_from_cart(product_id):
    cart = session.get("cart", {})
    cart.pop(str(product_id), None)
    session["cart"] = cart
    return redirect(url_for("cart"))


@app.route("/drafts")
def drafts():
    conn = get_db()
    rows = conn.execute("""
        SELECT d.id, d.quantity, d.status, d.created_at, p.name
        FROM order_drafts d
        JOIN products p ON p.id = d.product_id
        ORDER BY d.created_at DESC
    """).fetchall()
    conn.close()
    return render_template_string(DRAFTS, drafts=rows)


@app.route("/create-draft", methods=["POST"])
def create_draft():
    items, _ = cart_data()
    if not items:
        return redirect(url_for("cart"))
    conn = get_db()
    for item in items:
        conn.execute(
            "INSERT INTO order_drafts (product_id, quantity, status) VALUES (?, ?, ?)",
            (item["id"], item["quantity"], "draft")
        )
    conn.commit()
    conn.close()
    session["cart"] = {}  # 草稿创建后清空购物车
    return redirect(url_for("drafts"))


if __name__ == "__main__":
    init_db()
    app.run(debug=True)
