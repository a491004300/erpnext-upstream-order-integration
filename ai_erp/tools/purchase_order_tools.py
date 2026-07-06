"""采购订单工具 - 创建、查询采购订单"""

import frappe
from ai_erp.ai.tool_registry import register_tool


def create_supplier(supplier_name, supplier_group=None, contact=None, phone=None, email=None):
    """创建新供应商，如果已存在则返回现有供应商

    Args:
        supplier_name: 供应商名称
        supplier_group: 供应商分组，默认"上游供应商"
        contact: 联系人
        phone: 联系电话
        email: 邮箱

    Returns:
        dict: 供应商信息
    """
    if frappe.db.exists("Supplier", supplier_name):
        sup_doc = frappe.get_doc("Supplier", supplier_name)
        return {
            "name": sup_doc.name,
            "supplier_name": sup_doc.supplier_name,
            "supplier_group": sup_doc.supplier_group,
            "is_new": False,
            "message": f"供应商 {supplier_name} 已存在"
        }

    if not supplier_group:
        supplier_group = "上游供应商"

    if not frappe.db.exists("Supplier Group", supplier_group):
        sg = frappe.get_doc({
            "doctype": "Supplier Group",
            "supplier_group_name": supplier_group,
            "parent_supplier_group": "All Supplier Groups",
            "is_group": 0
        })
        sg.insert(ignore_permissions=True)

    sup_doc = frappe.get_doc({
        "doctype": "Supplier",
        "supplier_name": supplier_name,
        "supplier_group": supplier_group,
    })

    if contact or phone or email:
        remarks_parts = []
        if contact:
            remarks_parts.append(f"联系人: {contact}")
        if phone:
            remarks_parts.append(f"电话: {phone}")
        if email:
            remarks_parts.append(f"邮箱: {email}")
        sup_doc.remarks = "; ".join(remarks_parts)

    sup_doc.insert(ignore_permissions=True)

    return {
        "name": sup_doc.name,
        "supplier_name": sup_doc.supplier_name,
        "supplier_group": sup_doc.supplier_group,
        "is_new": True,
        "message": f"供应商 {supplier_name} 创建成功"
    }


@register_tool(
    name="create_purchase_order",
    description="创建采购订单草稿，需要供应商和商品信息。创建后需要用户确认才提交。",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称（必须是系统中已存在的供应商）"
            },
            "items": {
                "type": "array",
                "description": "商品明细列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "数量"},
                        "rate": {"type": "number", "description": "单价（可选）"},
                        "warehouse": {"type": "string", "description": "仓库（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "schedule_date": {
                "type": "string",
                "description": "预计交货日期（YYYY-MM-DD格式，默认为一周后）"
            }
        },
        "required": ["supplier", "items"]
    }
)
def create_purchase_order(supplier, items, schedule_date=None):
    """创建采购订单"""
    from datetime import datetime, timedelta

    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先在系统中设置默认公司")

    if not schedule_date:
        schedule_date = frappe.utils.add_days(frappe.utils.today(), 7)

    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    order_items = []
    for item in items:
        order_item = {
            "item_code": item["item_code"],
            "qty": item["qty"],
            "warehouse": item.get("warehouse") or default_warehouse,
        }
        if item.get("rate"):
            order_item["rate"] = item["rate"]
        order_items.append(order_item)

    po = frappe.get_doc({
        "doctype": "Purchase Order",
        "supplier": supplier,
        "company": company,
        "schedule_date": schedule_date,
        "items": order_items,
    })
    po.insert(ignore_permissions=True)

    return {
        "doctype": "Purchase Order",
        "docname": po.name,
        "supplier": supplier,
        "total": po.grand_total,
        "status": po.status,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "rate": item.rate,
                "amount": item.amount,
            }
            for item in po.items
        ],
    }


def create_and_submit_purchase_order(supplier, items, schedule_date=None,
                                     order_date=None, remarks=None):
    """创建并提交采购订单（一键完成，适用于上游对接自动流程）

    Args:
        supplier: 供应商名称
        items: 商品明细列表
        schedule_date: 预计交货日期
        order_date: 订单日期
        remarks: 备注

    Returns:
        dict: 采购订单信息
    """
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先在系统中设置默认公司")

    if not order_date:
        order_date = frappe.utils.today()

    if not schedule_date:
        schedule_date = frappe.utils.add_days(order_date, 7)

    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    order_items = []
    for item in items:
        order_item = {
            "item_code": item["item_code"],
            "qty": item["qty"],
            "warehouse": item.get("warehouse") or default_warehouse,
        }
        if item.get("rate"):
            order_item["rate"] = item["rate"]
        order_items.append(order_item)

    po = frappe.get_doc({
        "doctype": "Purchase Order",
        "supplier": supplier,
        "company": company,
        "transaction_date": order_date,
        "schedule_date": schedule_date,
        "items": order_items,
    })

    if remarks:
        po.remarks = remarks

    po.insert(ignore_permissions=True)
    po.submit()

    return {
        "doctype": "Purchase Order",
        "docname": po.name,
        "supplier": supplier,
        "total": po.grand_total,
        "status": po.status,
        "is_submitted": True,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "rate": item.rate,
                "amount": item.amount,
            }
            for item in po.items
        ],
    }


@register_tool(
    name="search_supplier",
    description="搜索供应商信息",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（供应商名称或编码）"
            }
        },
        "required": ["keyword"]
    }
)
def search_supplier(keyword):
    """搜索供应商"""
    suppliers = frappe.get_all(
        "Supplier",
        filters={"disabled": 0},
        or_filters=[
            ["name", "like", f"%{keyword}%"],
            ["supplier_name", "like", f"%{keyword}%"],
        ],
        fields=["name", "supplier_name", "supplier_group", "country"],
        limit=10,
    )

    return {
        "suppliers": suppliers,
        "count": len(suppliers),
    }


@register_tool(
    name="get_purchase_order_status",
    description="查询采购订单状态",
    parameters={
        "type": "object",
        "properties": {
            "purchase_order_id": {
                "type": "string",
                "description": "采购订单编号"
            }
        },
        "required": ["purchase_order_id"]
    }
)
def get_purchase_order_status(purchase_order_id):
    """查询采购订单状态（含入库进度）"""
    po = frappe.get_doc("Purchase Order", purchase_order_id)

    items_info = []
    for item in po.items:
        recv = item.received_qty or 0
        items_info.append({
            "item_code": item.item_code,
            "item_name": item.item_name,
            "qty": item.qty,
            "rate": item.rate,
            "received_qty": recv,
            "pending_qty": item.qty - recv,
            "fully_received": recv >= item.qty,
        })

    all_received = all(it["fully_received"] for it in items_info) if items_info else False
    none_received = all(it["received_qty"] == 0 for it in items_info) if items_info else True

    if all_received:
        receipt_status = "已全部入库"
    elif none_received:
        receipt_status = "未入库"
    else:
        receipt_status = "部分入库"

    return {
        "docname": po.name,
        "status": po.status,
        "docstatus": po.docstatus,
        "supplier": po.supplier,
        "total": po.grand_total,
        "schedule_date": po.schedule_date,
        "receipt_status": receipt_status,
        "all_received": all_received,
        "items": items_info,
    }


@register_tool(
    name="list_supplier_purchase_orders",
    description="查询某个供应商的采购订单列表，可按状态筛选（如查未入库的单子）",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称或编码"
            },
            "status": {
                "type": "string",
                "description": "订单状态筛选（Draft/To Receive and Bill/To Receive/Completed/Cancelled，可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": ["supplier"]
    }
)
def list_supplier_purchase_orders(supplier, status=None, limit=20):
    """查询供应商的采购订单列表"""
    filters = {"supplier": supplier}
    if status:
        filters["status"] = status

    orders = frappe.get_all(
        "Purchase Order",
        filters=filters,
        fields=["name", "supplier", "status", "transaction_date", "grand_total", "schedule_date"],
        order_by="transaction_date desc",
        limit=limit,
    )

    for order in orders:
        po_items = frappe.get_all(
            "Purchase Order Item",
            filters={"parent": order["name"]},
            fields=["qty", "received_qty"],
        )
        total_qty = sum(it.get("qty", 0) for it in po_items)
        total_received = sum(it.get("received_qty", 0) for it in po_items)
        order["total_qty"] = total_qty
        order["received_qty"] = total_received
        order["pending_qty"] = total_qty - total_received
        if total_received == 0:
            order["receipt_status"] = "未入库"
        elif total_received >= total_qty:
            order["receipt_status"] = "已全部入库"
        else:
            order["receipt_status"] = "部分入库"

    return {
        "supplier": supplier,
        "orders": orders,
        "count": len(orders),
    }


@register_tool(
    name="create_purchase_receipt",
    description="基于采购订单创建采购入库单（Purchase Receipt），用于确认收货入库。可整单入库或部分入库。支持auto_submit参数自动提交（提交后库存立即更新、采购订单入库进度同步刷新）。",
    parameters={
        "type": "object",
        "properties": {
            "purchase_order": {
                "type": "string",
                "description": "采购订单编号"
            },
            "items": {
                "type": "array",
                "description": "入库明细（可选，不传则按采购订单明细全量入库）",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "本次入库数量"},
                        "warehouse": {"type": "string", "description": "入库仓库（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "auto_submit": {
                "type": "boolean",
                "description": "是否自动提交（默认false仅创建草稿；true则创建后立即提交，库存立即更新）。用户明确确认入库时设为true。"
            }
        },
        "required": ["purchase_order"]
    }
)
def create_purchase_receipt(purchase_order, items=None, auto_submit=False):
    """基于采购订单创建采购入库单

    Args:
        purchase_order: 采购订单编号
        items: 入库明细（可选，None则按采购订单全量入库）
        auto_submit: 是否自动提交（True则创建后立即submit）

    Returns:
        dict: 创建结果，auto_submit=True时返回docstatus=1
    """
    if not frappe.db.exists("Purchase Order", purchase_order):
        return {"error": f"采购订单 {purchase_order} 不存在"}

    po = frappe.get_doc("Purchase Order", purchase_order)
    if po.docstatus != 1:
        return {"error": f"采购订单 {purchase_order} 未提交（当前状态: {po.docstatus}），无法入库"}

    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        company = po.company or frappe.db.get_single_value("Global Defaults", "default_company")
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    receipt_items = []
    if items:
        for item in items:
            po_item = None
            for pi in po.items:
                if pi.item_code == item["item_code"]:
                    po_item = pi
                    break
            if not po_item:
                return {"error": f"商品 {item['item_code']} 不在采购订单 {purchase_order} 中"}

            received_already = po_item.received_qty or 0
            pending = po_item.qty - received_already
            if item["qty"] > pending:
                return {"error": f"商品 {item['item_code']} 入库数量 {item['qty']} 超过待入库数量 {pending}"}

            receipt_items.append({
                "item_code": item["item_code"],
                "qty": item["qty"],
                "warehouse": item.get("warehouse") or default_warehouse,
                "purchase_order": purchase_order,
                "purchase_order_item": po_item.name,
                "rate": po_item.rate,
            })
    else:
        for po_item in po.items:
            received_already = po_item.received_qty or 0
            pending = po_item.qty - received_already
            if pending <= 0:
                continue
            receipt_items.append({
                "item_code": po_item.item_code,
                "qty": pending,
                "warehouse": default_warehouse,
                "purchase_order": purchase_order,
                "purchase_order_item": po_item.name,
                "rate": po_item.rate,
            })

    if not receipt_items:
        return {"error": f"采购订单 {purchase_order} 所有商品已全部入库，无需再次入库"}

    pr = frappe.get_doc({
        "doctype": "Purchase Receipt",
        "supplier": po.supplier,
        "company": po.company,
        "purchase_order": purchase_order,
        "items": receipt_items,
    })
    pr.insert(ignore_permissions=True)

    if auto_submit:
        try:
            pr.submit()
            pr.reload()
        except Exception as e:
            return {
                "doctype": "Purchase Receipt",
                "docname": pr.name,
                "supplier": pr.supplier,
                "purchase_order": purchase_order,
                "status": pr.status,
                "docstatus": pr.docstatus,
                "auto_submit_error": f"入库单已创建但提交失败: {str(e)}",
                "items": [
                    {
                        "item_code": item.item_code,
                        "item_name": item.item_name,
                        "qty": item.qty,
                        "warehouse": item.warehouse,
                        "rate": item.rate,
                    }
                    for item in pr.items
                ],
            }

    return {
        "doctype": "Purchase Receipt",
        "docname": pr.name,
        "supplier": pr.supplier,
        "purchase_order": purchase_order,
        "status": pr.status,
        "docstatus": pr.docstatus,
        "total": pr.grand_total,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "warehouse": item.warehouse,
                "rate": item.rate,
            }
            for item in pr.items
        ],
    }


@register_tool(
    name="submit_purchase_order",
    description="提交采购订单（将草稿状态变为已提交）",
    parameters={
        "type": "object",
        "properties": {
            "purchase_order_id": {
                "type": "string",
                "description": "采购订单编号"
            }
        },
        "required": ["purchase_order_id"]
    }
)
def submit_purchase_order(purchase_order_id):
    """提交采购订单"""
    po = frappe.get_doc("Purchase Order", purchase_order_id)
    po.submit()

    return {
        "doctype": "Purchase Order",
        "docname": po.name,
        "status": po.status,
        "message": f"采购订单 {po.name} 已提交",
    }