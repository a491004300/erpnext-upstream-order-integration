"""销售订单工具 - 创建、预览、提交销售订单"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_sales_order",
    description="创建销售订单草稿，需要客户和商品信息。创建后需要用户确认才提交。",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称（必须是系统中已存在的客户）"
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
            "delivery_date": {
                "type": "string",
                "description": "交货日期（YYYY-MM-DD格式，默认为今天）"
            }
        },
        "required": ["customer", "items"]
    }
)
def create_sales_order(customer, items, delivery_date=None):
    """创建销售订单"""
    from datetime import datetime

    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先在系统中设置默认公司")

    # 设置交货日期
    if not delivery_date:
        delivery_date = frappe.utils.today()

    # 获取默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        # 如果没有设置默认仓库，查找第一个仓库
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    # 构建订单明细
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

    # 创建销售订单
    so = frappe.get_doc({
        "doctype": "Sales Order",
        "customer": customer,
        "company": company,
        "delivery_date": delivery_date,
        "items": order_items,
    })
    so.insert(ignore_permissions=True)

    return {
        "doctype": "Sales Order",
        "docname": so.name,
        "customer": customer,
        "total": so.grand_total,
        "status": so.status,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "rate": item.rate,
                "amount": item.amount,
            }
            for item in so.items
        ],
    }


@register_tool(
    name="submit_sales_order",
    description="提交销售订单（将草稿状态变为已提交）",
    parameters={
        "type": "object",
        "properties": {
            "sales_order_id": {
                "type": "string",
                "description": "销售订单编号"
            }
        },
        "required": ["sales_order_id"]
    }
)
def submit_sales_order(sales_order_id):
    """提交销售订单"""
    so = frappe.get_doc("Sales Order", sales_order_id)
    so.submit()

    return {
        "doctype": "Sales Order",
        "docname": so.name,
        "status": so.status,
        "message": f"销售订单 {so.name} 已提交",
    }


@register_tool(
    name="get_sales_order_status",
    description="查询销售订单状态",
    parameters={
        "type": "object",
        "properties": {
            "sales_order_id": {
                "type": "string",
                "description": "销售订单编号"
            }
        },
        "required": ["sales_order_id"]
    }
)
def get_sales_order_status(sales_order_id):
    """查询销售订单状态（含发货进度）"""
    so = frappe.get_doc("Sales Order", sales_order_id)

    # Sales Order Item本身有delivered_qty字段记录已发货数量，直接使用
    items_info = []
    for item in so.items:
        delivered = item.delivered_qty or 0
        items_info.append({
            "item_code": item.item_code,
            "item_name": item.item_name,
            "qty": item.qty,
            "rate": item.rate,
            "delivered_qty": delivered,
            "pending_qty": item.qty - delivered,
            "fully_delivered": delivered >= item.qty,
        })

    all_delivered = all(it["fully_delivered"] for it in items_info) if items_info else False
    none_delivered = all(it["delivered_qty"] == 0 for it in items_info) if items_info else True

    if all_delivered:
        delivery_status = "已全部发货"
    elif none_delivered:
        delivery_status = "未发货"
    else:
        delivery_status = "部分发货"

    return {
        "docname": so.name,
        "status": so.status,
        "docstatus": so.docstatus,
        "customer": so.customer,
        "total": so.grand_total,
        "delivery_date": so.delivery_date,
        "delivery_status": delivery_status,
        "all_delivered": all_delivered,
        "items": items_info,
    }


@register_tool(
    name="list_customer_sales_orders",
    description="查询某个客户的销售订单列表，可按状态筛选",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称或编码"
            },
            "status": {
                "type": "string",
                "description": "订单状态筛选（Draft/To Deliver and Bill/To Deliver/Completed/Cancelled，可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": ["customer"]
    }
)
def list_customer_sales_orders(customer, status=None, limit=20):
    """查询客户的销售订单列表"""
    filters = {"customer": customer}
    if status:
        filters["status"] = status

    orders = frappe.get_all(
        "Sales Order",
        filters=filters,
        fields=["name", "customer", "status", "transaction_date", "grand_total", "delivery_date"],
        order_by="transaction_date desc",
        limit=limit,
    )

    # 补充每个订单的发货状态摘要
    for order in orders:
        so_items = frappe.get_all(
            "Sales Order Item",
            filters={"parent": order["name"]},
            fields=["qty", "delivered_qty"],
        )
        total_qty = sum(it.get("qty", 0) for it in so_items)
        total_delivered = sum(it.get("delivered_qty", 0) for it in so_items)
        order["total_qty"] = total_qty
        order["delivered_qty"] = total_delivered
        order["pending_qty"] = total_qty - total_delivered
        if total_delivered == 0:
            order["delivery_status"] = "未发货"
        elif total_delivered >= total_qty:
            order["delivery_status"] = "已全部发货"
        else:
            order["delivery_status"] = "部分发货"

    return {
        "customer": customer,
        "orders": orders,
        "count": len(orders),
    }


@register_tool(
    name="create_delivery_note",
    description="基于销售订单创建发货单（Delivery Note），用于确认发货出库。可整单发货或部分发货。",
    parameters={
        "type": "object",
        "properties": {
            "sales_order": {
                "type": "string",
                "description": "销售订单编号"
            },
            "items": {
                "type": "array",
                "description": "发货明细（可选，不传则按销售订单明细全量发货）",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "本次发货数量"},
                        "warehouse": {"type": "string", "description": "发货仓库（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            }
        },
        "required": ["sales_order"]
    }
)
def create_delivery_note(sales_order, items=None):
    """基于销售订单创建发货单"""
    if not frappe.db.exists("Sales Order", sales_order):
        return {"error": f"销售订单 {sales_order} 不存在"}

    so = frappe.get_doc("Sales Order", sales_order)
    if so.docstatus != 1:
        return {"error": f"销售订单 {sales_order} 未提交（当前状态: {so.docstatus}），无法发货"}

    # 获取默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        company = so.company or frappe.db.get_single_value("Global Defaults", "default_company")
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name

    # 构建发货明细
    delivery_items = []
    if items:
        for item in items:
            so_item = None
            for si in so.items:
                if si.item_code == item["item_code"]:
                    so_item = si
                    break
            if not so_item:
                return {"error": f"商品 {item['item_code']} 不在销售订单 {sales_order} 中"}

            delivered_already = so_item.delivered_qty or 0
            pending = so_item.qty - delivered_already
            if item["qty"] > pending:
                return {"error": f"商品 {item['item_code']} 发货数量 {item['qty']} 超过待发货数量 {pending}"}

            delivery_items.append({
                "item_code": item["item_code"],
                "qty": item["qty"],
                "warehouse": item.get("warehouse") or default_warehouse,
                "against_sales_order": sales_order,
                "so_detail": so_item.name,
                "rate": so_item.rate,
            })
    else:
        for so_item in so.items:
            delivered_already = so_item.delivered_qty or 0
            pending = so_item.qty - delivered_already
            if pending <= 0:
                continue
            delivery_items.append({
                "item_code": so_item.item_code,
                "qty": pending,
                "warehouse": default_warehouse,
                "against_sales_order": sales_order,
                "so_detail": so_item.name,
                "rate": so_item.rate,
            })

    if not delivery_items:
        return {"error": f"销售订单 {sales_order} 所有商品已全部发货，无需再次发货"}

    # 创建发货单
    dn = frappe.get_doc({
        "doctype": "Delivery Note",
        "customer": so.customer,
        "company": so.company,
        "items": delivery_items,
    })
    dn.insert(ignore_permissions=True)

    return {
        "doctype": "Delivery Note",
        "docname": dn.name,
        "customer": dn.customer,
        "sales_order": sales_order,
        "status": dn.status,
        "total": dn.grand_total,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "warehouse": item.warehouse,
                "rate": item.rate,
            }
            for item in dn.items
        ],
    }
