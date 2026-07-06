"""清理测试数据"""

import frappe


def cleanup_test_data():
    """清理测试数据"""
    # 删除"零售客户"客户分组（如果存在）
    if frappe.db.exists("Customer Group", "零售客户"):
        try:
            frappe.delete_doc("Customer Group", "零售客户", ignore_permissions=True)
            print("已删除客户分组: 零售客户")
        except Exception as e:
            print(f"删除客户分组失败: {e}")
    
    # 查看现有的非Group客户分组
    groups = frappe.get_all(
        "Customer Group",
        filters={"is_group": 0},
        fields=["name"],
    )
    print(f"\n现有非Group客户分组（{len(groups)}个）:")
    for g in groups:
        print(f"  - {g.name}")
    
    return {"cleaned": True}
