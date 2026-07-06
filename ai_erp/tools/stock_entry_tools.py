"""库存出入库工具 - 入库、出库操作"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_stock_entry_in",
    description="创建物料入库单（Stock Entry - Material Receipt），用于商品入库。支持auto_submit参数自动提交（提交后库存立即增加）。",
    parameters={
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "description": "入库商品列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "入库数量"},
                        "warehouse": {"type": "string", "description": "目标仓库"},
                        "basic_rate": {"type": "number", "description": "入库单价（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "remarks": {
                "type": "string",
                "description": "备注说明（可选）"
            },
            "auto_submit": {
                "type": "boolean",
                "description": "是否自动提交（默认false仅创建草稿；true则创建后立即提交，库存立即增加）。用户明确确认入库时设为true。"
            }
        },
        "required": ["items"]
    }
)
def create_stock_entry_in(items, remarks=None, auto_submit=False):
    """创建物料入库单

    Args:
        items: 入库商品列表
        remarks: 备注说明
        auto_submit: 是否自动提交（True则创建后立即submit）

    Returns:
        dict: 创建结果，auto_submit=True时返回docstatus=1
    """
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先设置默认公司")

    # 获取默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    # 构建入库明细
    entry_items = []
    for item in items:
        entry_item = {
            "item_code": item["item_code"],
            "qty": item["qty"],
            "t_warehouse": item.get("warehouse") or default_warehouse,
        }
        if item.get("basic_rate"):
            entry_item["basic_rate"] = item["basic_rate"]
        entry_items.append(entry_item)

    # 创建入库单
    se = frappe.get_doc({
        "doctype": "Stock Entry",
        "stock_entry_type": "Material Receipt",
        "company": company,
        "items": entry_items,
    })
    if remarks:
        se.remarks = remarks

    se.insert(ignore_permissions=True)

    # 自动提交：用户明确确认入库时立即提交
    if auto_submit:
        try:
            se.submit()
            se.reload()
        except Exception as e:
            return {
                "doctype": "Stock Entry",
                "docname": se.name,
                "type": "Material Receipt",
                "docstatus": se.docstatus,
                "auto_submit_error": f"入库单已创建但提交失败: {str(e)}",
                "items": [
                    {
                        "item_code": item.item_code,
                        "item_name": item.item_name,
                        "qty": item.qty,
                        "warehouse": item.t_warehouse,
                        "value": item.amount,
                    }
                    for item in se.items
                ],
            }

    return {
        "doctype": "Stock Entry",
        "docname": se.name,
        "type": "Material Receipt",
        "total_value": se.total_outgoing_value,
        "status": se.docstatus,
        "docstatus": se.docstatus,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "warehouse": item.t_warehouse,
                "value": item.amount,  # 修复：StockEntryDetail无basic_value属性，使用amount
            }
            for item in se.items
        ],
    }


@register_tool(
    name="create_stock_entry_out",
    description="创建物料出库单（Stock Entry - Material Issue），用于商品出库。支持auto_submit参数自动提交（提交后库存立即减少）。",
    parameters={
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "description": "出库商品列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "出库数量"},
                        "warehouse": {"type": "string", "description": "来源仓库"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "remarks": {
                "type": "string",
                "description": "备注说明（可选）"
            },
            "auto_submit": {
                "type": "boolean",
                "description": "是否自动提交（默认false仅创建草稿；true则创建后立即提交，库存立即减少）。用户明确确认出库时设为true。"
            }
        },
        "required": ["items"]
    }
)
def create_stock_entry_out(items, remarks=None, auto_submit=False):
    """创建物料出库单

    Args:
        items: 出库商品列表
        remarks: 备注说明
        auto_submit: 是否自动提交

    Returns:
        dict: 创建结果
    """
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先设置默认公司")

    # 获取默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    # 构建出库明细
    entry_items = []
    for item in items:
        entry_item = {
            "item_code": item["item_code"],
            "qty": item["qty"],
            "s_warehouse": item.get("warehouse") or default_warehouse,
        }
        entry_items.append(entry_item)

    # 创建出库单
    se = frappe.get_doc({
        "doctype": "Stock Entry",
        "stock_entry_type": "Material Issue",
        "company": company,
        "items": entry_items,
    })
    if remarks:
        se.remarks = remarks

    se.insert(ignore_permissions=True)

    # 自动提交
    if auto_submit:
        try:
            se.submit()
            se.reload()
        except Exception as e:
            return {
                "doctype": "Stock Entry",
                "docname": se.name,
                "type": "Material Issue",
                "docstatus": se.docstatus,
                "auto_submit_error": f"出库单已创建但提交失败: {str(e)}",
                "items": [
                    {
                        "item_code": item.item_code,
                        "item_name": item.item_name,
                        "qty": item.qty,
                        "warehouse": item.s_warehouse,
                        "value": item.amount,
                    }
                    for item in se.items
                ],
            }

    return {
        "doctype": "Stock Entry",
        "docname": se.name,
        "type": "Material Issue",
        "total_value": se.total_incoming_value,
        "status": se.docstatus,
        "docstatus": se.docstatus,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "warehouse": item.s_warehouse,
                "value": item.amount,  # 修复：StockEntryDetail无basic_value属性，使用amount
            }
            for item in se.items
        ],
    }


@register_tool(
    name="create_stock_transfer",
    description="创建物料转移单（Stock Entry - Material Transfer），用于仓库间转移。支持auto_submit参数自动提交（提交后库存立即转移）。",
    parameters={
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "description": "转移商品列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "转移数量"},
                        "from_warehouse": {"type": "string", "description": "来源仓库"},
                        "to_warehouse": {"type": "string", "description": "目标仓库"}
                    },
                    "required": ["item_code", "qty", "from_warehouse", "to_warehouse"]
                }
            },
            "remarks": {
                "type": "string",
                "description": "备注说明（可选）"
            },
            "auto_submit": {
                "type": "boolean",
                "description": "是否自动提交（默认false仅创建草稿；true则创建后立即提交，库存立即转移）。用户明确确认转移时设为true。"
            }
        },
        "required": ["items"]
    }
)
def create_stock_transfer(items, remarks=None, auto_submit=False):
    """创建物料转移单

    Args:
        items: 转移商品列表
        remarks: 备注说明
        auto_submit: 是否自动提交

    Returns:
        dict: 创建结果
    """
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先设置默认公司")

    # 构建转移明细
    entry_items = []
    for item in items:
        entry_items.append({
            "item_code": item["item_code"],
            "qty": item["qty"],
            "s_warehouse": item["from_warehouse"],
            "t_warehouse": item["to_warehouse"],
        })

    # 创建转移单
    se = frappe.get_doc({
        "doctype": "Stock Entry",
        "stock_entry_type": "Material Transfer",
        "company": company,
        "items": entry_items,
    })
    if remarks:
        se.remarks = remarks

    se.insert(ignore_permissions=True)

    # 自动提交
    if auto_submit:
        try:
            se.submit()
            se.reload()
        except Exception as e:
            return {
                "doctype": "Stock Entry",
                "docname": se.name,
                "type": "Material Transfer",
                "docstatus": se.docstatus,
                "auto_submit_error": f"转移单已创建但提交失败: {str(e)}",
                "items": [
                    {
                        "item_code": item.item_code,
                        "item_name": item.item_name,
                        "qty": item.qty,
                        "from": item.s_warehouse,
                        "to": item.t_warehouse,
                    }
                    for item in se.items
                ],
            }

    return {
        "doctype": "Stock Entry",
        "docname": se.name,
        "type": "Material Transfer",
        "status": se.docstatus,
        "docstatus": se.docstatus,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "from": item.s_warehouse,
                "to": item.t_warehouse,
            }
            for item in se.items
        ],
    }


@register_tool(
    name="get_stock_ledger",
    description="查询商品库存流水记录",
    parameters={
        "type": "object",
        "properties": {
            "item_code": {
                "type": "string",
                "description": "商品编码"
            },
            "warehouse": {
                "type": "string",
                "description": "仓库（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回记录数（默认10）"
            }
        },
        "required": ["item_code"]
    }
)
def get_stock_ledger(item_code, warehouse=None, limit=10):
    """查询库存流水"""
    filters = {"item_code": item_code}
    if warehouse:
        filters["warehouse"] = warehouse

    ledgers = frappe.get_all(
        "Stock Ledger Entry",
        filters=filters,
        fields=["name", "item_code", "warehouse", "actual_qty", "qty_after_transaction", "posting_date", "voucher_type", "voucher_no"],
        order_by="posting_date desc, creation desc",
        limit=limit,
    )

    return {
        "item_code": item_code,
        "records": ledgers,
        "count": len(ledgers),
    }