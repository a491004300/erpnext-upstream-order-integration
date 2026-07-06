"""测试 get_item_details 函数"""

import frappe


def test_get_item_details():
    """测试查询商品详情"""
    print("测试 get_item_details 函数")
    
    # 获取一个商品
    items = frappe.get_all("Item", filters={"disabled": 0}, limit=1)
    if not items:
        print("没有商品数据")
        return
    
    item_code = items[0].name
    print(f"测试商品: {item_code}")
    
    # 测试直接调用函数
    from ai_erp.tools.item_management_tools import get_item_details
    try:
        result = get_item_details(item_code)
        print(f"✅ 成功!")
        print(f"   item_code: {result.get('item_code')}")
        print(f"   item_name: {result.get('item_name')}")
        print(f"   stock_qty: {result.get('stock_qty')}")
    except Exception as e:
        print(f"❌ 失败: {e}")
        import traceback
        traceback.print_exc()


def test_frappe_get_all_with_sum():
    """测试 frappe.get_all 的 sum 语法"""
    print("\n测试 frappe.get_all 的 sum 语法")
    
    items = frappe.get_all("Item", filters={"disabled": 0}, limit=1)
    if not items:
        print("没有商品数据")
        return
    
    item_code = items[0].name
    
    # 测试各种 fields 写法
    print(f"\n商品: {item_code}")
    
    # 写法1: 字典语法 - 应该是正确的
    print("\n1. 字典语法 {'actual_qty': ('sum', 'actual_qty')}")
    try:
        bins = frappe.get_all(
            "Bin",
            filters={"item_code": item_code},
            fields={"actual_qty": ("sum", "actual_qty")},
        )
        print(f"   结果: {bins}")
    except Exception as e:
        print(f"   ❌ 错误: {e}")
    
    # 写法2: 列表语法 - 带聚合
    print("\n2. 列表语法 ['sum(actual_qty)']")
    try:
        bins = frappe.get_all(
            "Bin",
            filters={"item_code": item_code},
            fields=["sum(actual_qty)"],
        )
        print(f"   结果: {bins}")
    except Exception as e:
        print(f"   ❌ 错误: {e}")
    
    # 写法3: 列表语法 - 普通字段
    print("\n3. 列表语法 ['actual_qty']")
    try:
        bins = frappe.get_all(
            "Bin",
            filters={"item_code": item_code},
            fields=["actual_qty"],
        )
        print(f"   结果: {bins}")
    except Exception as e:
        print(f"   ❌ 错误: {e}")


if __name__ == "__main__":
    test_frappe_get_all_with_sum()
    test_get_item_details()
