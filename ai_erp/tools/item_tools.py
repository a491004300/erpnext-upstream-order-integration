"""商品工具 - 搜索商品、查询价格"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="search_item",
    description="搜索商品，支持按名称或编码模糊搜索",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "商品名称或编码关键词"
            }
        },
        "required": ["keyword"]
    }
)
def search_item(keyword):
    """按关键词搜索商品"""
    items = frappe.get_all(
        "Item",
        filters={
            "disabled": 0,
            "item_name": ["like", f"%{keyword}%"],
        },
        fields=["name", "item_name", "item_group", "stock_uom", "description"],
        limit=10,
    )

    # 也按编码搜索
    items_by_code = frappe.get_all(
        "Item",
        filters={
            "disabled": 0,
            "name": ["like", f"%{keyword}%"],
        },
        fields=["name", "item_name", "item_group", "stock_uom", "description"],
        limit=10,
    )

    # 合并去重
    seen = set()
    result = []
    for item in items + items_by_code:
        if item["name"] not in seen:
            seen.add(item["name"])
            result.append(item)

    return {"items": result[:10], "count": len(result)}


@register_tool(
    name="get_item_price",
    description="查询商品的销售价格。返回字段：item_code(商品编码)、price(价格)、price_list(价格表)、currency(货币)。如果商品未设置价格，price返回null。",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码"
            },
            "price_list": {
                "type": "string",
                "description": "价格表名称（可选，默认使用标准价格表）"
            }
        },
        "required": ["item_code"]
    }
)
def get_item_price(item_code, price_list=None):
    """查询商品在指定价格表中的价格"""
    if not price_list:
        # 获取默认销售价格表
        price_list = frappe.db.get_single_value("Selling Settings", "selling_price_list")

    if not price_list:
        price_list = "Standard Selling"

    price = frappe.get_all(
        "Item Price",
        filters={
            "item_code": item_code,
            "price_list": price_list,
            "selling": 1,
        },
        fields=["price_list_rate", "currency", "valid_from", "valid_upto"],
        limit=1,
    )

    if not price:
        return {"item_code": item_code, "price": None, "message": "未找到价格信息"}

    return {"item_code": item_code, "price": price[0]["price_list_rate"], "currency": price[0].get("currency", "CNY")}
