"""自动记账模块 - 入库自动生成采购发票、出库自动生成销售发票

业务规则（默认开启，无需用户确认）：
1. 采购入库单(Purchase Receipt)提交后 → 自动创建并提交采购发票(Purchase Invoice)，记录应付账款
2. 发货单(Delivery Note)提交后 → 自动创建并提交销售发票(Sales Invoice)，记录应收账款

设计要点：
- 通过Frappe的after_submit钩子触发，系统级自动化，不依赖AI工具调用
- 幂等性：通过检查是否已存在关联发票，避免重复创建
- 容错性：自动创建失败不影响原单据提交，仅记录错误日志
- 可配置：通过AI ERP Settings DocType的auto_invoicing_enabled字段控制开关（默认开启）
"""
import frappe
import json


def on_purchase_receipt_submit(doc, method=None):
    """采购入库单提交后的钩子：自动创建采购发票

    当采购入库单提交时，自动基于入库明细创建采购发票并提交，
    正式记录应付账款。用户无需手动操作。

    Args:
        doc: Purchase Receipt 文档对象
        method: 钩子调用的方法名（after_submit）
    """
    # 检查自动记账开关（默认开启）
    if not _is_auto_invoicing_enabled():
        return

    # 幂等性检查：如果该入库单已有关联的采购发票，跳过
    if _has_existing_purchase_invoice(doc.name):
        frappe.log_error(
            title=f"Auto Invoicing Skipped: {doc.name}",
            message=f"采购入库单 {doc.name} 已存在关联的采购发票，跳过自动创建"
        )
        return

    try:
        _create_purchase_invoice_from_receipt(doc)
    except Exception as e:
        # 自动记账失败不影响入库单本身，仅记录错误日志
        frappe.log_error(
            title=f"Auto Invoicing Failed: {doc.name}",
            message=f"采购入库单 {doc.name} 自动创建采购发票失败: {str(e)}\n\n"
                    f"入库单明细: {json.dumps([{'item_code': i.item_code, 'qty': i.qty, 'rate': i.rate} for i in doc.items], ensure_ascii=False, default=str)}"
        )


def on_delivery_note_submit(doc, method=None):
    """发货单提交后的钩子：自动创建销售发票

    当发货单提交时，自动基于发货明细创建销售发票并提交，
    正式记录应收账款。用户无需手动操作。

    Args:
        doc: Delivery Note 文档对象
        method: 钩子调用的方法名（after_submit）
    """
    # 检查自动记账开关（默认开启）
    if not _is_auto_invoicing_enabled():
        return

    # 幂等性检查：如果该发货单已有关联的销售发票，跳过
    if _has_existing_sales_invoice(doc.name):
        frappe.log_error(
            title=f"Auto Sales Invoicing Skipped: {doc.name}",
            message=f"发货单 {doc.name} 已存在关联的销售发票，跳过自动创建"
        )
        return

    try:
        _create_sales_invoice_from_delivery_note(doc)
    except Exception as e:
        # 自动记账失败不影响发货单本身，仅记录错误日志
        frappe.log_error(
            title=f"Auto Sales Invoicing Failed: {doc.name}",
            message=f"发货单 {doc.name} 自动创建销售发票失败: {str(e)}\n\n"
                    f"发货单明细: {json.dumps([{'item_code': i.item_code, 'qty': i.qty, 'rate': i.rate} for i in doc.items], ensure_ascii=False, default=str)}"
        )


def _is_auto_invoicing_enabled():
    """查询自动记账功能是否开启

    从 AI ERP Settings 单据读取配置，默认开启（配置不存在或字段为空时返回True）。
    这样确保新部署的实例默认启用自动记账功能。

    Returns:
        bool: True表示开启自动记账
    """
    try:
        # 尝试从 AI ERP Settings 读取配置
        if frappe.db.exists("AI ERP Settings", "AI ERP Settings"):
            enabled = frappe.db.get_value("AI ERP Settings", "AI ERP Settings", "auto_invoicing_enabled")
            # 字段不存在或为None时默认开启
            if enabled is not None:
                return bool(int(enabled))
        # 配置不存在时默认开启
        return True
    except Exception:
        # 读取配置异常时默认开启，确保功能不受配置表影响
        return True


def _has_existing_purchase_invoice(receipt_name):
    """检查采购入库单是否已存在关联的采购发票

    通过查询 Purchase Invoice Item 表中的 purchase_receipt 字段判断，
    避免重复创建。

    Args:
        receipt_name: 采购入库单名称

    Returns:
        bool: True表示已存在关联发票
    """
    existing = frappe.db.count(
        "Purchase Invoice Item",
        filters={"purchase_receipt": receipt_name, "docstatus": ["<", 2]}
    )
    return existing > 0


def _has_existing_sales_invoice(delivery_note_name):
    """检查发货单是否已存在关联的销售发票

    通过查询 Sales Invoice Item 表中的 delivery_note 字段判断，
    避免重复创建。

    Args:
        delivery_note_name: 发货单名称

    Returns:
        bool: True表示已存在关联发票
    """
    existing = frappe.db.count(
        "Sales Invoice Item",
        filters={"delivery_note": delivery_note_name, "docstatus": ["<", 2]}
    )
    return existing > 0


def _create_purchase_invoice_from_receipt(receipt_doc):
    """基于采购入库单创建并提交采购发票

    Args:
        receipt_doc: Purchase Receipt 文档对象
    """
    # 构建发票明细：从入库单明细中取数据
    invoice_items = []
    for item in receipt_doc.items:
        invoice_items.append({
            "item_code": item.item_code,
            "qty": item.qty,
            "rate": item.rate,
            "warehouse": item.warehouse,
            "purchase_receipt": receipt_doc.name,
            "purchase_receipt_item": item.name,
        })

    if not invoice_items:
        frappe.log_error(
            title=f"Auto Invoicing: Empty Items - {receipt_doc.name}",
            message=f"采购入库单 {receipt_doc.name} 明细为空，跳过创建发票"
        )
        return

    # 创建采购发票
    pi = frappe.get_doc({
        "doctype": "Purchase Invoice",
        "supplier": receipt_doc.supplier,
        "company": receipt_doc.company,
        "due_date": frappe.utils.add_days(frappe.utils.today(), 30),
        "items": invoice_items,
        "remarks": f"系统自动创建：基于采购入库单 {receipt_doc.name}",
    })
    pi.insert(ignore_permissions=True)
    pi.submit()  # 直接提交，正式记录应付账款

    frappe.logger().info(
        f"Auto Invoicing: 采购入库单 {receipt_doc.name} → 采购发票 {pi.name} 自动创建并提交成功"
    )


def _create_sales_invoice_from_delivery_note(delivery_doc):
    """基于发货单创建并提交销售发票

    Args:
        delivery_doc: Delivery Note 文档对象
    """
    # 构建发票明细：从发货单明细中取数据
    invoice_items = []
    for item in delivery_doc.items:
        invoice_item = {
            "item_code": item.item_code,
            "qty": item.qty,
            "rate": item.rate,
            "warehouse": item.warehouse,
            "delivery_note": delivery_doc.name,
            "dn_detail": item.name,
        }
        invoice_items.append(invoice_item)

    if not invoice_items:
        frappe.log_error(
            title=f"Auto Sales Invoicing: Empty Items - {delivery_doc.name}",
            message=f"发货单 {delivery_doc.name} 明细为空，跳过创建发票"
        )
        return

    # 创建销售发票
    si = frappe.get_doc({
        "doctype": "Sales Invoice",
        "customer": delivery_doc.customer,
        "company": delivery_doc.company,
        "posting_date": frappe.utils.today(),
        "due_date": frappe.utils.today(),
        "items": invoice_items,
        "remarks": f"系统自动创建：基于发货单 {delivery_doc.name}",
    })
    si.insert(ignore_permissions=True)
    si.submit()  # 直接提交，正式记录应收账款

    frappe.logger().info(
        f"Auto Sales Invoicing: 发货单 {delivery_doc.name} → 销售发票 {si.name} 自动创建并提交成功"
    )
