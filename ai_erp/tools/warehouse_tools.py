"""仓库管理工具 - 创建、查询仓库"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_warehouse",
    description="创建新仓库。需要仓库名称，其他信息可选。",
    parameters={
        "type": "object",
        "properties": {
            "warehouse_name": {
                "type": "string",
                "description": "仓库名称（必填）"
            },
            "warehouse_type": {
                "type": "string",
                "description": "仓库类型（可选，如：Transit/Store等）"
            },
            "parent_warehouse": {
                "type": "string",
                "description": "父仓库（可选，默认使用根仓库）"
            },
            "address": {
                "type": "string",
                "description": "仓库地址（可选）"
            },
            "company": {
                "type": "string",
                "description": "公司（可选，默认使用系统默认公司）"
            }
        },
        "required": ["warehouse_name"]
    }
)
def create_warehouse(warehouse_name, warehouse_type=None, parent_warehouse=None, address=None, company=None):
    """创建仓库"""
    # 获取默认公司
    if not company:
        company = frappe.db.get_single_value("Global Defaults", "default_company")

    # 获取根仓库
    if not parent_warehouse:
        parent_warehouse = frappe.db.get_value(
            "Warehouse",
            {"company": company, "is_group": 1, "parent_warehouse": ""},
            "name",
        )

    # 创建仓库
    warehouse = frappe.get_doc({
        "doctype": "Warehouse",
        "warehouse_name": warehouse_name,
        "company": company,
        "parent_warehouse": parent_warehouse,
    })
    if warehouse_type:
        warehouse.warehouse_type = warehouse_type
    if address:
        warehouse.address_line1 = address

    warehouse.insert(ignore_permissions=True)

    return {
        "doctype": "Warehouse",
        "docname": warehouse.name,
        "warehouse_name": warehouse_name,
        "company": company,
    }


@register_tool(
    name="list_warehouses",
    description="列出仓库，可按名称、公司筛选",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "company": {
                "type": "string",
                "description": "公司筛选（可选）"
            },
            "is_group": {
                "type": "boolean",
                "description": "是否只显示分组仓库（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_warehouses(keyword=None, company=None, is_group=None, limit=20):
    """列出仓库"""
    # 获取默认公司
    if not company:
        company = frappe.db.get_single_value("Global Defaults", "default_company")

    filters = {"company": company}
    if is_group is not None:
        filters["is_group"] = is_group

    warehouses = frappe.get_all(
        "Warehouse",
        filters=filters,
        or_filters=[
            ["name", "like", f"%{keyword}%"] if keyword else None,
            ["warehouse_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else [],
        fields=["name", "warehouse_name", "warehouse_type", "is_group", "parent_warehouse"],
        limit=limit,
    )

    return {
        "warehouses": warehouses,
        "count": len(warehouses),
    }


@register_tool(
    name="get_warehouse_stock",
    description="查询仓库库存明细",
    parameters={
        "type": "object",
        "properties": {
            "warehouse": {
                "type": "string",
                "description": "仓库名称"
            },
            "item_code": {
                "type": "string",
                "description": "商品编码（可选，不传则显示全部库存）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认50）"
            }
        },
        "required": ["warehouse"]
    }
)
def get_warehouse_stock(warehouse, item_code=None, limit=50):
    """查询仓库库存"""
    filters = {"warehouse": warehouse}
    if item_code:
        filters["item_code"] = item_code

    stock = frappe.get_all(
        "Bin",
        filters=filters,
        fields=["item_code", "warehouse", "actual_qty", "reserved_qty", "ordered_qty", "projected_qty"],
        limit=limit,
    )

    return {
        "warehouse": warehouse,
        "stock": stock,
        "count": len(stock),
    }


@register_tool(
    name="get_all_stock_summary",
    description="查询所有仓库库存汇总",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认100）"
            }
        },
        "required": []
    }
)
def get_all_stock_summary(item_code=None, limit=100):
    """查询库存汇总（包含商品名称，避免LLM引用不存在的字段生成undefined）"""
    filters = {}
    if item_code:
        filters["item_code"] = item_code

    stock = frappe.get_all(
        "Bin",
        filters=filters,
        fields=["item_code", "warehouse", "actual_qty", "reserved_qty", "projected_qty"],
        limit=limit,
    )

    # 批量查询商品名称，避免LLM因缺少item_name而生成undefined
    item_codes = list({s["item_code"] for s in stock if s.get("item_code")})
    item_names = {}
    if item_codes:
        items = frappe.get_all(
            "Item",
            filters={"name": ["in", item_codes]},
            fields=["name", "item_name"],
        )
        item_names = {it["name"]: it["item_name"] for it in items}

    # 汇总
    summary = {}
    for s in stock:
        code = s["item_code"]
        if code not in summary:
            summary[code] = {
                "item_code": code,
                "item_name": item_names.get(code, code),  # 提供商品名称，避免LLM引用undefined
                "total_qty": 0,
                "warehouses": [],
            }
        summary[code]["total_qty"] += s["actual_qty"]
        summary[code]["warehouses"].append({
            "warehouse": s["warehouse"],
            "qty": s["actual_qty"],
        })

    return {
        "summary": list(summary.values()),
        "count": len(summary),
    }