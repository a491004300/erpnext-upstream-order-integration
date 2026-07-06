"""库存工具 - 查询商品库存"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="get_item_stock",
    description="查询商品库存，可按仓库筛选。返回字段：item_code(商品编码)、total_qty(总库存)、warehouses(各仓库库存明细列表，每项含warehouse仓库名和qty数量)。不传warehouse参数时返回所有仓库的库存汇总。",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码"
            },
            "warehouse": {
                "type": "string",
                "description": "仓库名称（可选，不传则查询所有仓库）"
            }
        },
        "required": ["item_code"]
    }
)
def get_item_stock(item_code, warehouse=None):
    """查询商品库存"""
    if warehouse:
        # 查询指定仓库
        stock = frappe.get_all(
            "Bin",
            filters={"item_code": item_code, "warehouse": warehouse},
            fields=["warehouse", "actual_qty", "reserved_qty", "projected_qty"],
        )
    else:
        # 查询所有仓库
        stock = frappe.get_all(
            "Bin",
            filters={"item_code": item_code, "actual_qty": [">", 0]},
            fields=["warehouse", "actual_qty", "reserved_qty", "projected_qty"],
        )

    total_qty = sum(s.get("actual_qty", 0) for s in stock)

    return {
        "item_code": item_code,
        "total_qty": total_qty,
        "warehouses": stock,
        "warehouse_count": len(stock),
    }
