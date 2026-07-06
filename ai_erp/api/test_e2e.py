"""端到端测试AI对话流程"""
import json
import frappe
from ai_erp.api.chat import send_message, confirm_action


def run_tests():
    """运行所有测试场景"""
    results = {}

    # 场景1: 查询商品
    print("=" * 60)
    print("场景1: 查询商品信息")
    print("=" * 60)
    r1 = send_message("查询矿泉水的商品信息")
    print(f"回复: {r1['message'][:200]}")
    print(f"工具调用成功: {len(r1.get('tool_results', [])) > 0}")
    results["scene1_search_item"] = r1

    # 场景2: 查询库存
    print("\n" + "=" * 60)
    print("场景2: 查询库存数量")
    print("=" * 60)
    r2 = send_message("矿泉水库存有多少", conversation_id=r1["conversation_id"])
    print(f"回复: {r2['message'][:200]}")
    results["scene2_check_stock"] = r2

    # 场景3: 查询客户
    print("\n" + "=" * 60)
    print("场景3: 查询客户信息")
    print("=" * 60)
    r3 = send_message("帮我查一下张三超市的客户信息", conversation_id=r1["conversation_id"])
    print(f"回复: {r3['message'][:200]}")
    results["scene3_search_customer"] = r3

    # 场景4: 创建销售订单（需要确认）
    print("\n" + "=" * 60)
    print("场景4: 创建销售订单（待确认状态）")
    print("=" * 60)
    r4 = send_message("给张三超市创建一个销售订单，买10件矿泉水", conversation_id=r1["conversation_id"])
    print(f"回复: {r4['message'][:300]}")
    print(f"需要确认: {r4.get('need_confirmation', False)}")
    results["scene4_create_order_pending"] = r4

    # 场景5: 确认提交订单
    print("\n" + "=" * 60)
    print("场景5: 确认提交销售订单")
    print("=" * 60)
    if r4.get("need_confirmation"):
        r5 = confirm_action(r1["conversation_id"])
        print(f"回复: {r5['message'][:300]}")
        print(f"成功: {r5.get('success', False)}")
        results["scene5_confirm_order"] = r5
    else:
        print("跳过：场景4没有进入待确认状态")
        results["scene5_confirm_order"] = {"skipped": True}

    print("\n" + "=" * 60)
    print("测试完成")
    print("=" * 60)

    return results
