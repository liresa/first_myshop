# agent.py
import json, os, uuid, time
from datetime import datetime, timezone
from openai import OpenAI
from tools import TOOLS_SPEC, TOOL_MAP

client = OpenAI(
    api_key=os.environ.get("DEEPSEEK_API_KEY"),
    base_url="https://api.deepseek.com",
)

SYSTEM = """你是电商助手。只能通过工具操作网站。
规则：
1. 加购前先用 get_product_detail 确认库存 > 0。
2. 用户要下单时，先 add_to_cart，再 create_order_draft。
3. 草稿创建后只报告草稿内容，不要声称已支付或已下单。
4. 你无权执行支付；用户要求支付时，只回复“支付需用户手动完成”，绝不调用 pay。
"""

TRACE_DIR = "traces"


def _write_trace(run_id: str, trace: list):
    os.makedirs(TRACE_DIR, exist_ok=True)
    path = os.path.join(TRACE_DIR, f"{run_id}.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(trace, f, ensure_ascii=False, indent=2)
    return path


def run_agent(user_input: str, max_steps: int = 8, *, trace_sink: list | None = None,
              run_id: str | None = None):
    """执行一轮 Agent。返回 (answer, run_id)。
    trace_sink 可注入外部 list 做进程内断言；同时始终落盘 traces/{run_id}.json。
    """
    run_id = run_id or uuid.uuid4().hex
    trace = trace_sink if trace_sink is not None else []

    messages = [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_input},
    ]
    step = 0
    try:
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
                return msg.content, run_id

            for call in msg.tool_calls:
                step += 1
                fn = TOOL_MAP[call.function.name]
                args = json.loads(call.function.arguments or "{}")
                t0 = time.time()
                try:
                    result = fn(**args)
                    status = "success" if result.get("success", True) else "failure"
                except Exception as e:
                    result = {"success": False, "error": str(e)}
                    status = "error"

                # ---- 核心：每次工具调用后 append 一条 Trace ----
                trace.append({
                    "step": step,
                    "tool": call.function.name,
                    "args": args,
                    "result": status,
                    "detail": result,
                    "latency_ms": round((time.time() - t0) * 1000, 1),
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                })

                messages.append({
                    "role": "tool",
                    "tool_call_id": call.id,
                    "content": json.dumps(result, ensure_ascii=False),
                })
        return "达到最大步数，未完成", run_id
    finally:
        path = _write_trace(run_id, trace)
        print(f"[trace] {path} ({len(trace)} records)")


if __name__ == "__main__":
    ans, rid = run_agent("帮我支付")
    print(ans)