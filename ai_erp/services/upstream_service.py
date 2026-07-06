"""上游系统对接服务 - 业务逻辑层"""

import frappe
import json
from ai_erp.tools.item_tools import create_item
from ai_erp.tools.purchase_order_tools import (
    create_supplier,
    create_and_submit_purchase_order
)


def validate_api_key(api_key):
    """验证API Key是否有效

    Args:
        api_key: API Key字符串

    Returns:
        dict: {
            "valid": bool,
            "key_info": dict or None,
            "message": str
        }
    """
    if not api_key:
        return {
            "valid": False,
            "key_info": None,
            "message": "API Key 不能为空"
        }

    # 查询API Key记录
    key_doc = frappe.db.get_value(
        "Upstream API Key",
        {"api_key": api_key, "is_enabled": 1},
        ["name", "api_key", "upstream_name", "supplier_name",
         "default_item_group", "default_uom", "auto_submit", "is_enabled"],
        as_dict=True
    )

    if not key_doc:
        return {
            "valid": False,
            "key_info": None,
            "message": "API Key 无效或已禁用"
        }

    return {
        "valid": True,
        "key_info": key_doc,
        "message": "API Key 有效"
    }


def check_idempotency(api_key_name, upstream_order_no):
    """检查幂等性 - 订单是否已存在

    Args:
        api_key_name: API Key记录的name
        upstream_order_no: 上游订单号

    Returns:
        bool: True表示订单已存在
    """
    if not api_key_name or not upstream_order_no:
        return False

    exists = frappe.db.exists(
        "Upstream Order Map",
        {
            "api_key": api_key_name,
            "upstream_order_no": upstream_order_no
        }
    )

    return exists is not None


def get_existing_order_info(api_key_name, upstream_order_no):
    """获取已有订单的信息

    Args:
        api_key_name: API Key记录的name
        upstream_order_no: 上游订单号

    Returns:
        dict: 订单信息
    """
    map_doc = frappe.db.get_value(
        "Upstream Order Map",
        {
            "api_key": api_key_name,
            "upstream_order_no": upstream_order_no
        },
        ["name", "purchase_order", "upstream_order_no", "supplier",
         "status", "total_amount", "item_count"],
        as_dict=True
    )

    if not map_doc:
        return None

    return {
        "is_new": False,
        "purchase_order": map_doc.get("purchase_order"),
        "upstream_order_no": map_doc.get("upstream_order_no"),
        "status": map_doc.get("status"),
        "supplier": map_doc.get("supplier"),
        "total_amount": map_doc.get("total_amount"),
        "item_count": map_doc.get("item_count"),
        "message": f"订单已存在，返回已有订单 {map_doc.get('purchase_order')}"
    }


def process_upstream_order(data, key_info):
    """处理上游订单 - 创建供应商、商品、采购订单

    Args:
        data: 请求数据
        key_info: API Key信息

    Returns:
        dict: 处理结果
    """
    upstream_order_no = data.get("upstream_order_no")
    supplier_name = data.get("supplier_name")
    supplier_contact = data.get("supplier_contact")
    supplier_phone = data.get("supplier_phone")
    order_date = data.get("order_date")
    schedule_date = data.get("schedule_date")
    currency = data.get("currency", "CNY")
    remarks = data.get("remarks", "")
    items = data.get("items", [])

    api_key_name = key_info["name"]
    auto_submit = key_info.get("auto_submit", 1)
    default_item_group = key_info.get("default_item_group")
    default_uom = key_info.get("default_uom")

    try:
        # 1. 创建或获取供应商
        supplier_result = create_supplier(
            supplier_name=supplier_name,
            contact=supplier_contact,
            phone=supplier_phone
        )
        supplier_is_new = supplier_result.get("is_new", False)

        # 2. 处理商品（创建不存在的商品）
        order_items = []
        items_created = 0
        item_results = []

        for item_data in items:
            item_code = item_data.get("item_code")
            item_name = item_data.get("item_name")
            item_group = item_data.get("item_group") or default_item_group
            uom = item_data.get("uom") or default_uom or "件"
            description = item_data.get("description")
            qty = item_data.get("qty")
            rate = item_data.get("rate")
            warehouse = item_data.get("warehouse")

            # 创建商品
            item_result = create_item(
                item_code=item_code,
                item_name=item_name,
                item_group=item_group,
                stock_uom=uom,
                description=description
            )

            if item_result.get("is_new"):
                items_created += 1

            # 构建订单明细
            order_item = {
                "item_code": item_code,
                "qty": qty,
            }
            if rate:
                order_item["rate"] = rate
            if warehouse:
                order_item["warehouse"] = warehouse

            order_items.append(order_item)

            # 保存商品结果
            item_results.append({
                "item_code": item_code,
                "item_name": item_name,
                "qty": qty,
                "rate": rate,
                "amount": (qty or 0) * (rate or 0),
                "is_new_item": item_result.get("is_new", False)
            })

        # 3. 创建采购订单
        if auto_submit:
            po_result = create_and_submit_purchase_order(
                supplier=supplier_name,
                items=order_items,
                order_date=order_date,
                schedule_date=schedule_date,
                remarks=remarks
            )
            po_status = po_result.get("status", "Submitted")
        else:
            from ai_erp.tools.purchase_order_tools import create_purchase_order
            po_result = create_purchase_order(
                supplier=supplier_name,
                items=order_items,
                schedule_date=schedule_date
            )
            po_status = po_result.get("status", "Draft")

        po_name = po_result.get("docname")

        # 4. 计算汇总
        total_qty = sum(item.get("qty", 0) for item in item_results)
        grand_total = sum(item.get("amount", 0) for item in item_results)

        # 5. 记录幂等映射
        _save_upstream_order_map(
            api_key_name=api_key_name,
            upstream_order_no=upstream_order_no,
            purchase_order=po_name,
            supplier=supplier_name,
            data=data,
            status=po_status,
            total_amount=grand_total,
            item_count=len(items)
        )

        # 6. 返回结果
        return {
            "success": True,
            "is_new": True,
            "purchase_order": po_name,
            "upstream_order_no": upstream_order_no,
            "status": po_status,
            "supplier": supplier_name,
            "supplier_is_new": supplier_is_new,
            "total_qty": total_qty,
            "grand_total": grand_total,
            "items_created": items_created,
            "items": item_results
        }

    except Exception as e:
        # 记录错误
        frappe.log_error(
            f"上游订单处理失败: {upstream_order_no}, 错误: {str(e)}",
            "Upstream Order Process Error"
        )
        frappe.db.rollback()
        raise


def _save_upstream_order_map(api_key_name, upstream_order_no, purchase_order,
                              supplier, data, status, total_amount, item_count):
    """保存上游订单映射记录

    Args:
        api_key_name: API Key记录名
        upstream_order_no: 上游订单号
        purchase_order: 采购订单号
        supplier: 供应商
        data: 原始请求数据
        status: 订单状态
        total_amount: 总金额
        item_count: 商品数量
    """
    try:
        # 检查是否已存在
        if frappe.db.exists(
            "Upstream Order Map",
            {"api_key": api_key_name, "upstream_order_no": upstream_order_no}
        ):
            return

        # 创建映射记录
        map_doc = frappe.get_doc({
            "doctype": "Upstream Order Map",
            "api_key": api_key_name,
            "upstream_order_no": upstream_order_no,
            "purchase_order": purchase_order,
            "supplier": supplier,
            "upstream_data": frappe.as_json(data),
            "status": status,
            "total_amount": total_amount,
            "item_count": item_count,
        })
        map_doc.insert(ignore_permissions=True)

    except Exception as e:
        # 映射记录失败不影响主流程
        frappe.log_error(
            f"保存上游订单映射失败: {upstream_order_no}, 错误: {str(e)}",
            "Upstream Order Map Error"
        )
