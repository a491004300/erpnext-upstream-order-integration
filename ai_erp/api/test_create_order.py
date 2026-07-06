"""单独测试创建订单场景"""
import json
import frappe
from ai_erp.api.chat import send_message, confirm_action


def test_create_order():
    """单独测试创建销售订单（全新会话）"""
    print("=" * 60)
    print("测试：全新会话直接创建销售订单")
    print("=" * 60)

    r1 = send_message("给张三超市创建一个销售订单，买10件矿泉水")
    print(f"回复: {r1['message'][:500]}")
    print(f"需要确认: {r1.get('need_confirmation', False)}")
    print(f"工具调用: {[t['tool'] for t in r1.get('tool_results', [])]}")
    print()

    if r1.get("need_confirmation"):
        print("确认提交订单...")
        r2 = confirm_action(r1["conversation_id"])
        print(f"回复: {r2['message'][:500]}")
        print(f"成功: {r2.get('success', False)}")
    else:
        print("没有进入确认状态，失败")

    return {"conversation_id": r1.get("conversation_id")}
