"""商品管理工具 - 创建、修改、查询商品"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_item",
    description="创建新商品。需要商品名称和编码，其他信息可选。",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码（必填）"
            },
            "item_name": {
                "type": "string",
                "description": "商品名称（必填）"
            },
            "item_group": {
                "type": "string",
                "description": "商品分组（可选，默认使用系统默认分组）"
            },
            "stock_uom": {
                "type": "string",
                "description": "库存单位（可选，默认件/Pcs）"
            },
            "is_stock_item": {
                "type": "boolean",
                "description": "是否库存商品（默认True）"
            },
            "description": {
                "type": "string",
                "description": "商品描述（可选）"
            },
            "standard_rate": {
                "type": "number",
                "description": "标准售价（可选）"
            },
            "valuation_rate": {
                "type": "number",
                "description": "成本价（可选）"
            },
            "brand": {
                "type": "string",
                "description": "品牌（可选）"
            }
        },
        "required": ["item_code", "item_name"]
    }
)
def create_item(item_code, item_name, item_group=None, stock_uom=None, is_stock_item=True, description=None, standard_rate=None, valuation_rate=None, brand=None):
    """创建商品"""
    # 获取默认值
    if not item_group:
        item_group = frappe.db.get_single_value("Stock Settings", "item_group") or "All Item Groups"
    if not stock_uom:
        stock_uom = "Pcs"

    # 创建商品
    item = frappe.get_doc({
        "doctype": "Item",
        "item_code": item_code,
        "item_name": item_name,
        "item_group": item_group,
        "stock_uom": stock_uom,
        "is_stock_item": is_stock_item,
    })
    if description:
        item.description = description
    if standard_rate:
        item.standard_rate = standard_rate
    if valuation_rate:
        item.valuation_rate = valuation_rate
    if brand:
        item.brand = brand

    item.insert(ignore_permissions=True)

    return {
        "doctype": "Item",
        "docname": item.name,
        "item_code": item_code,
        "item_name": item_name,
        "item_group": item_group,
        "stock_uom": stock_uom,
    }


@register_tool(
    name="update_item",
    description="修改商品信息。需要商品编码，其他字段可选修改。",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码"
            },
            "new_name": {
                "type": "string",
                "description": "新商品名称（可选）"
            },
            "item_group": {
                "type": "string",
                "description": "商品分组（可选）"
            },
            "standard_rate": {
                "type": "number",
                "description": "标准售价（可选）"
            },
            "valuation_rate": {
                "type": "number",
                "description": "成本价（可选）"
            },
            "description": {
                "type": "string",
                "description": "商品描述（可选）"
            },
            "disabled": {
                "type": "boolean",
                "description": "是否禁用（可选）"
            }
        },
        "required": ["item_code"]
    }
)
def update_item(item_code, new_name=None, item_group=None, standard_rate=None, valuation_rate=None, description=None, disabled=None):
    """修改商品"""
    item = frappe.get_doc("Item", item_code)

    if new_name:
        item.item_name = new_name
    if item_group:
        item.item_group = item_group
    if standard_rate:
        item.standard_rate = standard_rate
    if valuation_rate:
        item.valuation_rate = valuation_rate
    if description:
        item.description = description
    if disabled is not None:
        item.disabled = disabled

    item.save(ignore_permissions=True)

    return {
        "doctype": "Item",
        "docname": item.name,
        "item_name": item.item_name,
        "updated": True,
    }


@register_tool(
    name="get_item_details",
    description="查询商品详细信息，包括价格、库存、描述等",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码"
            }
        },
        "required": ["item_code"]
    }
)
def get_item_details(item_code):
    """查询商品详情"""
    item = frappe.get_doc("Item", item_code)

    # 获取库存（使用Python的sum函数，避免SQL函数字符串问题）
    bins = frappe.get_all(
        "Bin",
        filters={"item_code": item_code},
        fields=["actual_qty"],
    )
    stock_qty = sum(b["actual_qty"] for b in bins) if bins else 0

    return {
        "item_code": item.item_code,
        "item_name": item.item_name,
        "item_group": item.item_group,
        "stock_uom": item.stock_uom,
        "is_stock_item": item.is_stock_item,
        "standard_rate": item.standard_rate,
        "valuation_rate": item.valuation_rate,
        "description": item.description,
        "brand": item.brand,
        "stock_qty": stock_qty,
        "disabled": item.disabled,
    }


@register_tool(
    name="list_items",
    description="列出商品，可按名称、分组、品牌筛选",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "item_group": {
                "type": "string",
                "description": "商品分组筛选（可选）"
            },
            "brand": {
                "type": "string",
                "description": "品牌筛选（可选）"
            },
            "is_stock_item": {
                "type": "boolean",
                "description": "是否库存商品筛选（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_items(keyword=None, item_group=None, brand=None, is_stock_item=None, limit=20):
    """列出商品"""
    filters = {"disabled": 0}
    if item_group:
        filters["item_group"] = item_group
    if brand:
        filters["brand"] = brand
    if is_stock_item is not None:
        filters["is_stock_item"] = is_stock_item

    items = frappe.get_all(
        "Item",
        filters=filters,
        or_filters=[
            ["item_code", "like", f"%{keyword}%"] if keyword else None,
            ["item_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else [],
        fields=["item_code", "item_name", "item_group", "stock_uom", "standard_rate", "brand"],
        limit=limit,
    )

    return {
        "items": items,
        "count": len(items),
    }