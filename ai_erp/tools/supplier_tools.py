"""供应商管理工具 - 创建、修改、查询供应商"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_supplier",
    description="创建新供应商。需要供应商名称，其他信息可选。",
    parameters={
        "type": "object",
        "properties": {
            "supplier_name": {
                "type": "string",
                "description": "供应商名称（必填）"
            },
            "supplier_type": {
                "type": "string",
                "description": "供应商类型：Individual（个人）或Company（公司），默认Company"
            },
            "supplier_group": {
                "type": "string",
                "description": "供应商分组（可选，默认使用系统默认分组）"
            },
            "country": {
                "type": "string",
                "description": "国家（可选）"
            },
            "email_id": {
                "type": "string",
                "description": "邮箱地址（可选）"
            },
            "phone": {
                "type": "string",
                "description": "电话号码（可选）"
            },
            "address": {
                "type": "string",
                "description": "地址（可选）"
            }
        },
        "required": ["supplier_name"]
    }
)
def create_supplier(supplier_name, supplier_type=None, supplier_group=None, country=None, email_id=None, phone=None, address=None):
    """创建供应商"""
    # 获取默认供应商分组
    if not supplier_group:
        supplier_group = frappe.db.get_single_value("Buying Settings", "supplier_group") or "All Suppliers"

    # 创建供应商
    supplier = frappe.get_doc({
        "doctype": "Supplier",
        "supplier_name": supplier_name,
        "supplier_type": supplier_type or "Company",
        "supplier_group": supplier_group,
    })
    if country:
        supplier.country = country

    supplier.insert(ignore_permissions=True)

    # 添加联系人
    if email_id or phone:
        contact = frappe.get_doc({
            "doctype": "Contact",
            "first_name": supplier_name,
            "email_id": email_id,
            "phone": phone,
            "links": [{"link_doctype": "Supplier", "link_name": supplier.name}],
        })
        contact.insert(ignore_permissions=True)

    # 添加地址
    if address:
        addr = frappe.get_doc({
            "doctype": "Address",
            "address_title": supplier_name,
            "address_type": "Billing",
            "address_line1": address,
            "links": [{"link_doctype": "Supplier", "link_name": supplier.name}],
        })
        addr.insert(ignore_permissions=True)

    return {
        "doctype": "Supplier",
        "docname": supplier.name,
        "supplier_name": supplier_name,
        "supplier_type": supplier.supplier_type,
        "supplier_group": supplier.supplier_group,
    }


@register_tool(
    name="update_supplier",
    description="更新供应商信息。需要供应商名称或编码，其他字段可选修改。",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称或编码"
            },
            "new_name": {
                "type": "string",
                "description": "新供应商名称（可选）"
            },
            "supplier_type": {
                "type": "string",
                "description": "供应商类型（可选）"
            },
            "supplier_group": {
                "type": "string",
                "description": "供应商分组（可选）"
            },
            "country": {
                "type": "string",
                "description": "国家（可选）"
            },
            "disabled": {
                "type": "boolean",
                "description": "是否禁用（可选）"
            }
        },
        "required": ["supplier"]
    }
)
def update_supplier(supplier, new_name=None, supplier_type=None, supplier_group=None, country=None, disabled=None):
    """更新供应商"""
    sup = frappe.get_doc("Supplier", supplier)

    if new_name:
        sup.supplier_name = new_name
    if supplier_type:
        sup.supplier_type = supplier_type
    if supplier_group:
        sup.supplier_group = supplier_group
    if country:
        sup.country = country
    if disabled is not None:
        sup.disabled = disabled

    sup.save(ignore_permissions=True)

    return {
        "doctype": "Supplier",
        "docname": sup.name,
        "supplier_name": sup.supplier_name,
        "updated": True,
    }


@register_tool(
    name="get_supplier_details",
    description="查询供应商详细信息，包括联系方式、地址、余额等",
    parameters={
        "type": "object",
        "properties": {
            "supplier": {
                "type": "string",
                "description": "供应商名称或编码"
            }
        },
        "required": ["supplier"]
    }
)
def get_supplier_details(supplier):
    """查询供应商详情"""
    sup = frappe.get_doc("Supplier", supplier)

    # 获取联系人（通过Dynamic Link表查询，不能用filters={"links":...}）
    contacts = frappe.db.sql("""
        SELECT c.name, c.first_name, c.email_id, c.phone
        FROM `tabContact` c
        INNER JOIN `tabDynamic Link` dl ON dl.parent = c.name
        WHERE dl.link_doctype = 'Supplier' AND dl.link_name = %s
    """, (supplier,), as_dict=True)

    # 获取地址（同样通过Dynamic Link表查询）
    addresses = frappe.db.sql("""
        SELECT a.name, a.address_title, a.address_line1, a.city, a.country
        FROM `tabAddress` a
        INNER JOIN `tabDynamic Link` dl ON dl.parent = a.name
        WHERE dl.link_doctype = 'Supplier' AND dl.link_name = %s
    """, (supplier,), as_dict=True)

    # 获取余额（使用Python的sum函数）
    gl = frappe.get_all(
        "GL Entry",
        filters={"party_type": "Supplier", "party": supplier},
        fields=["debit", "credit"],
    )
    total_debit = sum(g["debit"] for g in gl) if gl else 0
    total_credit = sum(g["credit"] for g in gl) if gl else 0
    balance = total_credit - total_debit

    return {
        "name": sup.name,
        "supplier_name": sup.supplier_name,
        "supplier_type": sup.supplier_type,
        "supplier_group": sup.supplier_group,
        "country": sup.country,
        "disabled": sup.disabled,
        "contacts": contacts,
        "addresses": addresses,
        "balance": balance,
    }


@register_tool(
    name="list_suppliers",
    description="列出供应商，可按名称搜索、按分组筛选",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "supplier_group": {
                "type": "string",
                "description": "供应商分组筛选（可选）"
            },
            "disabled": {
                "type": "boolean",
                "description": "是否包含已禁用（默认False）"
            },
            "limit": {
                "type": "integer",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_suppliers(keyword=None, supplier_group=None, disabled=False, limit=20):
    """列出供应商"""
    filters = {"disabled": disabled if disabled else 0}

    suppliers = frappe.get_all(
        "Supplier",
        filters=filters,
        or_filters=[
            ["name", "like", f"%{keyword}%"] if keyword else None,
            ["supplier_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else [],
        fields=["name", "supplier_name", "supplier_type", "supplier_group", "country"],
        limit=limit,
    )

    return {
        "suppliers": suppliers,
        "count": len(suppliers),
    }