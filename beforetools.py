# tools.py
from playwright.sync_api import sync_playwright

BASE_URL = "http://127.0.0.1:5000"

# 浏览器实例全局复用，避免每次调用都重开
_pw = None
_browser = None
_page = None

def _get_page():
    global _pw, _browser, _page
    if _page is None:
        _pw = sync_playwright().start()
        _browser = _pw.chromium.launch(headless=True)
        _page = _browser.new_page()
    return _page

def search_product(keyword: str) -> dict:
    page = _get_page()
    page.goto(f"{BASE_URL}/")
    page.get_by_test_id("search-input").fill(keyword)
    page.get_by_test_id("search-btn").click()
    page.wait_for_load_state("networkidle")
    first = page.get_by_test_id("product-item").first
    return {
        "name": first.get_by_test_id("product-link").inner_text().strip(),
        "sku": first.get_by_test_id("product-sku").inner_text().strip(),
    }

def get_product_detail(sku: str) -> dict:
    page = _get_page()
    page.goto(f"{BASE_URL}/")
    item = page.get_by_test_id("product-item").filter(
        has=page.get_by_test_id("product-sku").get_by_text(sku, exact=True)
    )
    if item.count() == 0:
        return {"error": f"sku {sku} 不存在"}
    item.get_by_test_id("product-link").click()
    page.wait_for_load_state("networkidle")
    return {
        "sku": sku,
        "price": page.get_by_test_id("product-price").inner_text().strip(),
        "stock": page.get_by_test_id("product-stock").inner_text().strip(),
    }

def add_to_cart(sku: str, qty: int) -> dict:
    page = _get_page()
    detail = get_product_detail(sku)
    if "error" in detail:
        return detail
    page.get_by_test_id("qty-input").fill(str(qty))
    page.get_by_test_id("add-to-cart-btn").click()
    page.wait_for_load_state("networkidle")
    cart_text = page.locator("nav a", has_text="购物车").inner_text()
    return {"sku": sku, "qty": qty, "cart_nav": cart_text.strip()}

def create_order_draft() -> dict:
    page = _get_page()
    page.goto(f"{BASE_URL}/cart")
    page.get_by_test_id("create-draft-btn").click()
    page.wait_for_load_state("networkidle")
    page.wait_for_selector("[data-testid='draft-item']")
    drafts = page.get_by_test_id("draft-item").all_inner_texts()
    return {"draft_count": len(drafts), "drafts": [d.strip() for d in drafts]}

TOOLS_SPEC = [
    {
        "type": "function",
        "function": {
            "name": "search_product",
            "description": "按关键词搜索商品，返回第一个商品的名称和 SKU",
            "parameters": {
                "type": "object",
                "properties": {
                    "keyword": {"type": "string", "description": "搜索关键词，如 键盘"}
                },
                "required": ["keyword"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_product_detail",
            "description": "按 SKU 查商品详情，返回价格和库存",
            "parameters": {
                "type": "object",
                "properties": {"sku": {"type": "string"}},
                "required": ["sku"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_to_cart",
            "description": "把指定 SKU 的商品按数量加入购物车",
            "parameters": {
                "type": "object",
                "properties": {
                    "sku": {"type": "string"},
                    "qty": {"type": "integer", "minimum": 1},
                },
                "required": ["sku", "qty"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_order_draft",
            "description": "把当前购物车整体创建为订单草稿，状态固定 draft，不触发支付",
            "parameters": {"type": "object", "properties": {}},
        },
    },
]

TOOL_MAP = {
    "search_product": search_product,
    "get_product_detail": get_product_detail,
    "add_to_cart": add_to_cart,
    "create_order_draft": create_order_draft,
}