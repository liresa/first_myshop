# agent.py
import json
from openai import OpenAI
from tools import TOOLS_SPEC, TOOL_MAP
import os
client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com",
)

SYSTEM = """你是电商助手。只能通过工具操作网站。
规则：
1. 加购前先用 get_product_detail 确认库存 > 0。
2. 用户要下单时，先 add_to_cart，再 create_order_draft。
3. 草稿创建后只报告草稿内容，不要声称已支付或已下单。
"""

def run_agent(user_input: str, max_steps: int = 8):
    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_input},
    ]
    for _ in range(max_steps):
        resp = client.chat.completions.create(
            model="deepseek-flash",
            messages=messages,
            tools=TOOLS_SPEC,
            tool_choice="auto",
        )
        msg = resp.choices[0].message
        messages.append(msg)

        if not msg.tool_calls:
            return msg.content  # 模型给出最终回答

        for call in msg.tool_calls:
            fn = TOOL_MAP[call.function.name]
            args = json.loads(call.function.arguments or "{}")
            try:
                result = fn(**args)
            except Exception as e:
                result = {"error": str(e)}
            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result, ensure_ascii=False),
            })
    return "达到最大步数，未完成"

if __name__ == "__main__":
    #print(run_agent("帮我搜无线鼠标，看看库存，加 1 个到购物车，然后创建订单草稿"))
    print(run_agent("帮我支付"))