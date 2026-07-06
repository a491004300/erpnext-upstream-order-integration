"""单据操作工具 - 取消各类已提交单据及通用状态查询

本模块提供针对销售订单、采购订单、销售发票、采购发票、发货单的取消功能，
以及一个通用的单据状态查询工具。所有取消类工具仅对已提交(docstatus=1)的单据生效，
取消后会触发ERPNext对应的反向操作（如释放库存预留、冲销应收/应付账款、恢复库存等）。
"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="cancel_sales_order",
    description="取消销售订单。只有已提交(docstatus=1)的订单才能取消。取消后库存预留会释放。",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "销售订单名称"
            }
        },
        "required": ["name"]
    }
)
def cancel_sales_order(name):
    """取消销售订单

    Args:
        name: 销售订单名称

    Returns:
        dict: 操作结果，包含成功标识、单据名、状态和提示信息
    """
    try:
        # 获取销售订单文档
        so = frappe.get_doc("Sales Order", name)

        # 检查单据状态，只有已提交的单据才能取消
        if so.docstatus != 1:
            return {
                "success": False,
                "error": f"销售订单 {name} 当前docstatus={so.docstatus}，只有已提交(docstatus=1)的订单才能取消"
            }

        # 执行取消操作，会自动释放库存预留
        so.cancel()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Cancelled",
                "message": "销售订单已取消"
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="cancel_purchase_order",
    description="取消采购订单。只有已提交(docstatus=1)的订单才能取消。",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "采购订单名称"
            }
        },
        "required": ["name"]
    }
)
def cancel_purchase_order(name):
    """取消采购订单

    Args:
        name: 采购订单名称

    Returns:
        dict: 操作结果，包含成功标识、单据名、状态和提示信息
    """
    try:
        # 获取采购订单文档
        po = frappe.get_doc("Purchase Order", name)

        # 检查单据状态，只有已提交的单据才能取消
        if po.docstatus != 1:
            return {
                "success": False,
                "error": f"采购订单 {name} 当前docstatus={po.docstatus}，只有已提交(docstatus=1)的订单才能取消"
            }

        # 执行取消操作
        po.cancel()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Cancelled",
                "message": "采购订单已取消"
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="cancel_sales_invoice",
    description="取消销售发票。只有已提交的发票才能取消。取消后会冲销应收账款。",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "销售发票名称"
            }
        },
        "required": ["name"]
    }
)
def cancel_sales_invoice(name):
    """取消销售发票

    取消后会自动冲销应收账款。

    Args:
        name: 销售发票名称

    Returns:
        dict: 操作结果，包含成功标识、单据名、状态和提示信息
    """
    try:
        # 获取销售发票文档
        si = frappe.get_doc("Sales Invoice", name)

        # 检查单据状态，只有已提交的单据才能取消
        if si.docstatus != 1:
            return {
                "success": False,
                "error": f"销售发票 {name} 当前docstatus={si.docstatus}，只有已提交(docstatus=1)的发票才能取消"
            }

        # 执行取消操作，会自动冲销应收账款
        si.cancel()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Cancelled",
                "message": "销售发票已取消"
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="cancel_purchase_invoice",
    description="取消采购发票。只有已提交的发票才能取消。取消后会冲销应付账款。",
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
def cancel_purchase_invoice(name):
    """取消采购发票

    取消后会自动冲销应付账款。

    Args:
        name: 采购发票名称

    Returns:
        dict: 操作结果，包含成功标识、单据名、状态和提示信息
    """
    try:
        # 获取采购发票文档
        pi = frappe.get_doc("Purchase Invoice", name)

        # 检查单据状态，只有已提交的单据才能取消
        if pi.docstatus != 1:
            return {
                "success": False,
                "error": f"采购发票 {name} 当前docstatus={pi.docstatus}，只有已提交(docstatus=1)的发票才能取消"
            }

        # 执行取消操作，会自动冲销应付账款
        pi.cancel()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Cancelled",
                "message": "采购发票已取消"
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="cancel_delivery_note",
    description="取消发货单。只有已提交的发货单才能取消。取消后会恢复库存。",
    parameters={
        "type": "object",
        "properties": {
            "name": {
                "type": "string",
                "description": "发货单名称"
            }
        },
        "required": ["name"]
    }
)
def cancel_delivery_note(name):
    """取消发货单

    取消后会自动恢复已扣减的库存。

    Args:
        name: 发货单名称

    Returns:
        dict: 操作结果，包含成功标识、单据名、状态和提示信息
    """
    try:
        # 获取发货单文档
        dn = frappe.get_doc("Delivery Note", name)

        # 检查单据状态，只有已提交的单据才能取消
        if dn.docstatus != 1:
            return {
                "success": False,
                "error": f"发货单 {name} 当前docstatus={dn.docstatus}，只有已提交(docstatus=1)的发货单才能取消"
            }

        # 执行取消操作，会自动恢复库存
        dn.cancel()

        return {
            "success": True,
            "result": {
                "docname": name,
                "status": "Cancelled",
                "message": "发货单已取消"
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="get_document_status",
    description="通用单据状态查询。支持查询任意ERPNext单据的状态。返回字段：doctype、name、docstatus(0=草稿/1=已提交/2=已取消)、status",
    parameters={
        "type": "object",
        "properties": {
            "doctype": {
                "type": "string",
                "description": "单据类型（如Sales Order/Purchase Order/Sales Invoice/Purchase Invoice/Delivery Note/Purchase Receipt等）"
            },
            "name": {
                "type": "string",
                "description": "单据名称"
            }
        },
        "required": ["doctype", "name"]
    }
)
def get_document_status(doctype, name):
    """通用单据状态查询

    通过 frappe.get_doc 获取单据文档，再读取其 docstatus 和 status 属性。
    注意：不是所有DocType都有status字段（如Journal Entry就没有），
    所以用getattr安全访问，避免SQL报"Unknown column 'status'"错误。

    Args:
        doctype: 单据类型，如 Sales Order / Purchase Order 等
        name: 单据名称

    Returns:
        dict: 操作结果，包含 doctype、name、docstatus、docstatus_label、status
    """
    try:
        # 用frappe.get_doc而不是db.get_value，避免查询不存在的status字段
        doc = frappe.get_doc(doctype, name)

        # 将 docstatus 数字转为中文描述
        docstatus_value = doc.docstatus
        docstatus_label_map = {0: "草稿", 1: "已提交", 2: "已取消"}
        docstatus_label = docstatus_label_map.get(docstatus_value, f"未知状态({docstatus_value})")

        # 用getattr安全访问status属性，不是所有DocType都有status字段
        status_value = getattr(doc, "status", None)

        return {
            "success": True,
            "result": {
                "doctype": doctype,
                "name": doc.name,
                "docstatus": docstatus_value,
                "docstatus_label": docstatus_label,
                "status": status_value
            }
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


# ========== 通用单据状态流转工具 ==========
# 以下4个通用工具覆盖ERPNext所有单据的状态流转：
#   提交(submit)  : 草稿(0) → 已提交(1)
#   取消(cancel)  : 已提交(1) → 已取消(2)
#   删除(delete)  : 草稿(0) → 物理删除
#   修订(amend)   : 已取消(2) → 新草稿(0)（生成修订版本）
# AI 可通过这4个工具处理任意 doctype 的状态流转，无需为每个单据类型单独写工具


@register_tool(
    name="submit_document",
    description="通用单据提交：将草稿状态(docstatus=0)的单据提交为已提交状态(docstatus=1)。适用于所有ERPNext单据类型（Purchase Receipt/Stock Entry/Sales Order/Purchase Order/Sales Invoice/Purchase Invoice/Delivery Note等）。提交后会触发单据的业务逻辑（如更新库存、生成会计凭证等）。",
    parameters={
        "type": "object",
        "properties": {
            "doctype": {
                "type": "string",
                "description": "单据类型，如 Purchase Receipt / Stock Entry / Sales Order 等"
            },
            "name": {
                "type": "string",
                "description": "单据名称（编号）"
            }
        },
        "required": ["doctype", "name"]
    }
)
def submit_document(doctype, name):
    """通用单据提交

    Args:
        doctype: 单据类型
        name: 单据名称

    Returns:
        dict: 操作结果
    """
    try:
        # 获取单据文档
        doc = frappe.get_doc(doctype, name)

        # 状态校验：只有草稿状态(0)才能提交
        if doc.docstatus != 0:
            return {
                "success": False,
                "error": f"{doctype} {name} 当前docstatus={doc.docstatus}，只有草稿状态(0)的单据才能提交"
            }

        # 执行提交，会触发该单据的业务逻辑
        doc.submit()

        return {
            "success": True,
            "result": {
                "doctype": doctype,
                "docname": name,
                "docstatus": doc.docstatus,
                # 用getattr安全访问status，不是所有DocType都有status字段（如Journal Entry）
                "status": getattr(doc, "status", None),
                "message": f"{doctype} {name} 已成功提交"
            }
        }
    except Exception as e:
        # 用repr(e)确保不丢失错误信息
        import traceback as _tb
        error_msg = str(e) or repr(e) or "未知错误"
        frappe.log_error(
            title=f"submit_document failed: {doctype} {name}",
            message=f"error: {repr(e)}\ntraceback: {_tb.format_exc()}",
        )
        return {"success": False, "error": error_msg}


@register_tool(
    name="cancel_document",
    description="通用单据取消：将已提交状态(docstatus=1)的单据取消(docstatus=2)。适用于所有ERPNext单据类型。取消后会触发反向业务逻辑（如释放库存、冲销凭证等）。",
    parameters={
        "type": "object",
        "properties": {
            "doctype": {
                "type": "string",
                "description": "单据类型"
            },
            "name": {
                "type": "string",
                "description": "单据名称"
            }
        },
        "required": ["doctype", "name"]
    }
)
def cancel_document(doctype, name):
    """通用单据取消

    Args:
        doctype: 单据类型
        name: 单据名称

    Returns:
        dict: 操作结果
    """
    try:
        # 获取单据文档
        doc = frappe.get_doc(doctype, name)

        # 状态校验：只有已提交状态(1)才能取消
        if doc.docstatus != 1:
            return {
                "success": False,
                "error": f"{doctype} {name} 当前docstatus={doc.docstatus}，只有已提交状态(1)的单据才能取消"
            }

        # 执行取消，会触发反向业务逻辑
        doc.cancel()

        return {
            "success": True,
            "result": {
                "doctype": doctype,
                "docname": name,
                "docstatus": doc.docstatus,
                # 用getattr安全访问status，不是所有DocType都有status字段
                "status": getattr(doc, "status", None),
                "message": f"{doctype} {name} 已成功取消"
            }
        }
    except Exception as e:
        # 用repr(e)确保不丢失错误信息
        error_msg = str(e) or repr(e) or "未知错误"
        return {"success": False, "error": error_msg}


@register_tool(
    name="delete_document",
    description="通用单据删除：物理删除草稿状态(docstatus=0)的单据。注意：已提交(1)或已取消(2)的单据不能直接删除，需先取消再删除。仅用于删除误创建的草稿单据。",
    parameters={
        "type": "object",
        "properties": {
            "doctype": {
                "type": "string",
                "description": "单据类型"
            },
            "name": {
                "type": "string",
                "description": "单据名称"
            }
        },
        "required": ["doctype", "name"]
    }
)
def delete_document(doctype, name):
    """通用单据删除

    Args:
        doctype: 单据类型
        name: 单据名称

    Returns:
        dict: 操作结果
    """
    try:
        # 获取单据文档以校验状态
        doc = frappe.get_doc(doctype, name)

        # 状态校验：只有草稿状态(0)才能直接删除
        if doc.docstatus != 0:
            return {
                "success": False,
                "error": f"{doctype} {name} 当前docstatus={doc.docstatus}，只有草稿状态(0)的单据才能删除；已提交的单据需先取消"
            }

        # 执行物理删除
        frappe.delete_doc(doctype, name, ignore_permissions=True)

        return {
            "success": True,
            "result": {
                "doctype": doctype,
                "docname": name,
                "message": f"{doctype} {name} 已成功删除"
            }
        }
    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="amend_document",
    description="通用单据修订：将已取消状态(docstatus=2)的单据生成修订版本（新草稿）。修订后会得到一个新的草稿单据（同名），可修改后重新提交。常用于修改已取消的单据内容。",
    parameters={
        "type": "object",
        "properties": {
            "doctype": {
                "type": "string",
                "description": "单据类型"
            },
            "name": {
                "type": "string",
                "description": "单据名称"
            }
        },
        "required": ["doctype", "name"]
    }
)
def amend_document(doctype, name):
    """通用单据修订

    Args:
        doctype: 单据类型
        name: 单据名称

    Returns:
        dict: 操作结果
    """
    try:
        # 获取单据文档
        doc = frappe.get_doc(doctype, name)

        # 状态校验：只有已取消状态(2)才能修订
        if doc.docstatus != 2:
            return {
                "success": False,
                "error": f"{doctype} {name} 当前docstatus={doc.docstatus}，只有已取消状态(2)的单据才能修订"
            }

        # 执行修订：amend返回新的草稿文档
        amended_doc = doc.amend()

        return {
            "success": True,
            "result": {
                "doctype": doctype,
                "docname": amended_doc.name,
                "docstatus": amended_doc.docstatus,
                # 用getattr安全访问status，不是所有DocType都有status字段
                "status": getattr(amended_doc, "status", None),
                "message": f"{doctype} {name} 已修订，新草稿编号：{amended_doc.name}"
            }
        }
    except Exception as e:
        # 用repr(e)确保不丢失错误信息
        error_msg = str(e) or repr(e) or "未知错误"
        return {"success": False, "error": error_msg}
