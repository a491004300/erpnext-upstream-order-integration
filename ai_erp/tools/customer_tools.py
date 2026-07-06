"""客户工具 - 搜索客户信息"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="search_customer",
    description="搜索客户，支持按名称模糊搜索",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "客户名称关键词"
            }
        },
        "required": ["keyword"]
    }
)
def search_customer(keyword):
    """按关键词搜索客户"""
    customers = frappe.get_all(
        "Customer",
        filters={
            "disabled": 0,
            "customer_name": ["like", f"%{keyword}%"],
        },
        fields=["name", "customer_name", "customer_group", "territory", "default_price_list"],
        limit=10,
    )

    return {"customers": customers, "count": len(customers)}
