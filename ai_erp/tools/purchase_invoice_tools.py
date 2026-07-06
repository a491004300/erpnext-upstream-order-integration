"""采购发票工具 - 创建、提交、查询采购发票及供应商发票列表

采购付款流程：采购订单 → 采购入库 → 采购发票 → 付款。
本模块提供采购发票（Purchase Invoice）草稿创建、提交、状态查询
以及按供应商查询发票列表等工具函数。
"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_purchase_invoice",
    description="创建采购发票（Purchase Invoice）草稿。用于采购付款流程：采购订单→采购入库→采购发票→付款。可基于采购入库单创建（此时items可不填，自动从入库单取明细），也可独立创建（此时items必填）。",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称（必须是系统中已存在的供应商）"
            },
            "items": {
                "type": "array",
                "description": "商品明细列表（独立创建时必填；若提供 purchase_receipt 则可不填，自动从入库单取明细）",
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
            "purchase_receipt": {
                "type": "string",
                "description": "关联的采购入库单名称（如MAT-PRE-2026-00001），基于入库单创建时填写，此时items可不填"
            },
            "due_date": {
                "type": "string",
                "description": "到期日期（YYYY-MM-DD格式，默认为今天+30天）"
            },
            "bill_no": {
                "type": "string",
                "description": "供应商发票号（可选）"
            },
            "bill_date": {
                "type": "string",
                "description": "供应商发票日期（YYYY-MM-DD格式，可选）"
            },
            "auto_submit": {
                "type": "boolean",
                "description": "是否自动提交（默认false仅创建草稿；true则创建后立即提交，正式记录应付账款）。用户明确确认开票时设为true。"
            }
        },
        "required": ["supplier"]
    }
)
def create_purchase_invoice(supplier, items=None, purchase_receipt=None, due_date=None, bill_no=None, bill_date=None, auto_submit=False):
    """创建采购发票草稿，可基于采购入库单或独立创建

    Args:
        supplier: 供应商名称
        items: 商品明细（有purchase_receipt时可省略）
        purchase_receipt: 关联采购入库单名称
        due_date: 到期日期
        bill_no: 供应商发票号
        bill_date: 供应商发票日期
        auto_submit: 是否自动提交

    Returns:
        dict: 创建结果
    """
    try:
        # 获取默认公司
        company = frappe.db.get_single_value("Global Defaults", "default_company")
        if not company:
            frappe.throw("请先在系统中设置默认公司")

        # 设置默认到期日期为今天+30天
        if not due_date:
            due_date = frappe.utils.add_days(frappe.utils.today(), 30)

        # 构建发票明细
        invoice_items = []
        if purchase_receipt:
            # 基于采购入库单创建：从入库单明细中取数据
            pr = frappe.get_doc("Purchase Receipt", purchase_receipt)
            for pr_item in pr.items:
                invoice_items.append({
                    "item_code": pr_item.item_code,
                    "qty": pr_item.qty,
                    "rate": pr_item.rate,
                    "warehouse": pr_item.warehouse,
                    "purchase_receipt": purchase_receipt,
                    "purchase_receipt_item": pr_item.name,
                })
        else:
            # 独立创建：必须提供items
            if not items:
                return {"success": False, "error": "独立创建采购发票时必须提供items参数，或提供purchase_receipt参数基于入库单创建"}
            for item in items:
                invoice_item = {
                    "item_code": item["item_code"],
                    "qty": item["qty"],
                }
                if item.get("rate"):
                    invoice_item["rate"] = item["rate"]
                if item.get("warehouse"):
                    invoice_item["warehouse"] = item["warehouse"]
                invoice_items.append(invoice_item)

        if not invoice_items:
            return {"success": False, "error": "发票明细为空，无法创建采购发票"}

        # 创建采购发票文档
        pi_doc = {
            "doctype": "Purchase Invoice",
            "supplier": supplier,
            "company": company,
            "due_date": due_date,
            "items": invoice_items,
        }
        # 供应商发票号与发票日期（可选）
        if bill_no:
            pi_doc["bill_no"] = bill_no
        if bill_date:
            pi_doc["bill_date"] = bill_date

        pi = frappe.get_doc(pi_doc)
        pi.insert(ignore_permissions=True)

        # 自动提交：用户明确确认开票时立即提交，正式记录应付账款
        if auto_submit:
            try:
                pi.submit()
                pi.reload()
            except Exception as e:
                return {
                    "success": False,
                    "error": f"采购发票已创建({pi.name})但提交失败: {str(e)}",
                    "result": {"docname": pi.name, "docstatus": pi.docstatus}
                }

        return {
            "success": True,
            "result": {
                "docname": pi.name,
                "status": pi.status,
                "docstatus": pi.docstatus,
                "total": pi.total,
                "message": "采购发票已创建" + ("并提交" if auto_submit else ""),
            },
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="submit_purchase_invoice",
    description="提交采购发票（将草稿状态变为已提交）",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "采购发票名称"
            }
        },
        "required": ["name"]
    }
)
def submit_purchase_invoice(name):
    """提交采购发票，将草稿状态变更为已提交"""
    try:
        pi = frappe.get_doc("Purchase Invoice", name)
        pi.submit()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Submitted",
                "message": "采购发票已提交",
            },
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="get_purchase_invoice_status",
    description="查询采购发票状态。返回字段：supplier(供应商)、total(合计)、grand_total(含税合计)、outstanding_amount(未付金额)、paid_amount(已付金额)、status(状态：Draft/Submitted/Paid/Unpaid/Overdue)、items(明细)",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "采购发票名称"
            }
        },
        "required": ["name"]
    }
)
def get_purchase_invoice_status(name):
    """查询采购发票状态及明细"""
    try:
        pi = frappe.get_doc("Purchase Invoice", name)

        # 构建明细列表
        items_info = []
        for item in pi.items:
            items_info.append({
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "rate": item.rate,
                "amount": item.amount,
            })

        return {
            "success": True,
            "result": {
                "docname": pi.name,
                "supplier": pi.supplier,
                "total": pi.total,
                "grand_total": pi.grand_total,
                "outstanding_amount": pi.outstanding_amount,
                "paid_amount": pi.paid_amount,
                "status": pi.status,
                "items": items_info,
            },
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="list_supplier_purchase_invoices",
    description="查询某个供应商的采购发票列表。返回字段：name(发票号)、posting_date(日期)、total(金额)、status(状态)、outstanding_amount(未付金额)",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称"
            },
            "status": {
                "type": "string",
                "description": "状态筛选（Draft/Submitted/Paid/Unpaid/Overdue，可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": ["supplier"]
    }
)
def list_supplier_purchase_invoices(supplier, status=None, limit=20):
    """查询某个供应商的采购发票列表，可按状态筛选"""
    try:
        # 关键修复：查询前先commit，确保能看到自动记账钩子刚创建的发票
        # after_submit钩子在submit()内部同步执行创建发票，但事务可能未commit
        # 导致frappe.get_all在另一个事务中查不到最新数据
        frappe.db.commit()

        # 基础过滤：供应商 + 未取消（docstatus < 2）
        filters = {"supplier": supplier, "docstatus": ["<", 2]}
        if status:
            filters["status"] = status

        invoices = frappe.get_all(
            "Purchase Invoice",
            filters=filters,
            fields=["name", "posting_date", "total", "status", "outstanding_amount"],
            order_by="posting_date desc",
            limit=limit,
        )

        return {
            "success": True,
            "result": {
                "supplier": supplier,
                "invoices": invoices,
                "count": len(invoices),
            },
        }
    except Exception as e:
        return {"success": False, "error": str(e)}
