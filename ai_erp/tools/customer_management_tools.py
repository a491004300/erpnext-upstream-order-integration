"""客户管理工具 - 创建、修改、查询客户"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_customer",
    description="创建新客户。需要客户名称，其他信息可选。",
    parameters={
        "type": "object",
        "properties": {
            "customer_name": {
                "type": "string",
                "description": "客户名称（必填）"
            },
            "customer_type": {
                "type": "string",
                "description": "客户类型：Individual（个人）或 Company（公司），默认Company"
            },
            "customer_group": {
                "type": "string",
                "description": "客户分组（可选，默认使用系统默认分组）"
            },
            "territory": {
                "type": "string",
                "description": "区域（可选，默认使用系统默认区域）"
            },
            "email": {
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
        "required": ["customer_name"]
    }
)
def create_customer(customer_name, customer_type=None, customer_group=None,
                    territory=None, email=None, phone=None, address=None):
    """创建客户"""
    # 获取默认值
    if not customer_type:
        customer_type = "Company"
    
    # 获取有效的客户分组（非Group类型）
    if not customer_group:
        # 优先从Selling Settings获取
        default_group = frappe.db.get_single_value("Selling Settings", "customer_group")
        if default_group:
            # 检查是否是Group类型
            is_group = frappe.db.get_value("Customer Group", default_group, "is_group")
            if not is_group:
                customer_group = default_group
        
        # 如果还是没有，找第一个非Group的分组
        if not customer_group:
            groups = frappe.get_all(
                "Customer Group",
                filters={"is_group": 0},
                fields=["name"],
                limit=1
            )
            if groups:
                customer_group = groups[0].name
            else:
                # 实在没有就创建一个"零售客户组"分组（注意：分组名不能与客户名相同）
                cg = frappe.get_doc({
                    "doctype": "Customer Group",
                    "customer_group_name": "零售客户组",
                    "is_group": 0,
                    "parent_customer_group": "All Customer Groups",
                })
                cg.insert(ignore_permissions=True)
                customer_group = "零售客户组"
    
    # 获取有效的区域（非Group类型）
    if not territory:
        default_territory = frappe.db.get_single_value("Selling Settings", "territory")
        if default_territory:
            is_group = frappe.db.get_value("Territory", default_territory, "is_group")
            if not is_group:
                territory = default_territory
        
        if not territory:
            territories = frappe.get_all(
                "Territory",
                filters={"is_group": 0},
                fields=["name"],
                limit=1
            )
            if territories:
                territory = territories[0].name
            else:
                territory = "中国"

    # 创建客户
    customer = frappe.get_doc({
        "doctype": "Customer",
        "customer_name": customer_name,
        "customer_type": customer_type,
        "customer_group": customer_group,
        "territory": territory,
    })

    # 添加联系人信息
    if email or phone:
        contact = frappe.get_doc({
            "doctype": "Contact",
            "first_name": customer_name,
            "email_ids": [{"email_id": email}] if email else [],
            "phone_nos": [{"phone": phone}] if phone else [],
            "links": [{"link_doctype": "Customer", "link_name": customer_name}],
        })
        contact.insert(ignore_permissions=True)

    # 添加地址
    if address:
        addr = frappe.get_doc({
            "doctype": "Address",
            "address_title": customer_name,
            "address_type": "Billing",
            "address_line1": address,
            "links": [{"link_doctype": "Customer", "link_name": customer_name}],
        })
        addr.insert(ignore_permissions=True)

    customer.insert(ignore_permissions=True)

    return {
        "doctype": "Customer",
        "docname": customer.name,
        "customer_name": customer_name,
        "customer_type": customer_type,
        "customer_group": customer_group,
        "territory": territory,
    }


@register_tool(
    name="update_customer",
    description="修改客户信息。需要客户名称或编码，其他字段可选修改。",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称或编码"
            },
            "new_name": {
                "type": "string",
                "description": "新客户名称（可选）"
            },
            "customer_type": {
                "type": "string",
                "description": "客户类型（可选）"
            },
            "customer_group": {
                "type": "string",
                "description": "客户分组（可选）"
            },
            "territory": {
                "type": "string",
                "description": "区域（可选）"
            },
            "disabled": {
                "type": "boolean",
                "description": "是否禁用（可选）"
            }
        },
        "required": ["customer"]
    }
)
def update_customer(customer, new_name=None, customer_type=None,
                    customer_group=None, territory=None, disabled=None):
    """修改客户信息"""
    # 查找客户
    cust = frappe.get_doc("Customer", customer)

    # 更新字段
    if new_name:
        cust.customer_name = new_name
    if customer_type:
        cust.customer_type = customer_type
    if customer_group:
        cust.customer_group = customer_group
    if territory:
        cust.territory = territory
    if disabled is not None:
        cust.disabled = disabled

    cust.save(ignore_permissions=True)

    return {
        "doctype": "Customer",
        "docname": cust.name,
        "customer_name": cust.customer_name,
        "updated": True,
    }


@register_tool(
    name="get_customer_details",
    description="查询客户详细信息，包括联系方式、地址、余额等",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称或编码"
            }
        },
        "required": ["customer"]
    }
)
def get_customer_details(customer):
    """查询客户详情

    通过tabDynamic Link表JOIN查询Contact和Address（links是Table子表不能直接作为filters）
    """
    cust = frappe.get_doc("Customer", customer)

    # 获取联系人（通过tabDynamic Link JOIN，不能用filters={"links":...}）
    contacts = frappe.db.sql("""
        SELECT c.name, c.first_name, c.email_id, c.phone
        FROM tabContact c
        INNER JOIN tabDynamic Link dl ON dl.parent = c.name
        WHERE dl.link_doctype = 'Customer' AND dl.link_name = %s
    """, (customer,), as_dict=True)

    # 获取地址（同样通过tabDynamic Link JOIN）
    addresses = frappe.db.sql("""
        SELECT a.name, a.address_title, a.address_type, a.address_line1, a.city
        FROM tabAddress a
        INNER JOIN tabDynamic Link dl ON dl.parent = a.name
        WHERE dl.link_doctype = 'Customer' AND dl.link_name = %s
    """, (customer,), as_dict=True)

    # 获取余额（使用Python的sum函数）
    gl = frappe.get_all(
        "GL Entry",
        filters={"party_type": "Customer", "party": customer},
        fields=["debit", "credit"],
    )
    total_debit = sum(g["debit"] for g in gl) if gl else 0
    total_credit = sum(g["credit"] for g in gl) if gl else 0
    balance = total_debit - total_credit

    return {
        "name": cust.name,
        "customer_name": cust.customer_name,
        "customer_type": cust.customer_type,
        "customer_group": cust.customer_group,
        "territory": cust.territory,
        "disabled": cust.disabled,
        "contacts": contacts,
        "addresses": addresses,
        "balance": balance,
    }


@register_tool(
    name="list_customers",
    description="列出所有客户，支持按名称、分组、区域筛选",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "customer_group": {
                "type": "string",
                "description": "客户分组筛选（可选）"
            },
            "territory": {
                "type": "string",
                "description": "区域筛选（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_customers(keyword=None, customer_group=None, territory=None, limit=20):
    """列出客户，支持按名称、分组、区域筛选"""
    filters = {"disabled": 0}
    # 应用分组和区域筛选（之前漏掉了）
    if customer_group:
        filters["customer_group"] = customer_group
    if territory:
        filters["territory"] = territory

    customers = frappe.get_all(
        "Customer",
        filters=filters,
        or_filters=[
            ["name", "like", f"%{keyword}%"] if keyword else None,
            ["customer_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else None,
        fields=["name", "customer_name", "customer_type", "customer_group", "territory"],
        limit=limit,
    )

    return {
        "customers": customers,
        "count": len(customers),
    }