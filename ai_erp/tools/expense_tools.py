"""费用类型工具 - 创建、查询费用类型"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_expense_claim_type",
    description="创建费用报销类型。需要费用类型名称。",
    parameters={
        "type": "object",
        "properties": {
            "expense_claim_type_name": {
                "type": "string",
                "description": "费用类型名称"
            },
            "description": {
                "type": "string",
                "description": "描述（可选）"
            },
            "default_account": {
                "type": "string",
                "description": "默认会计科目（可选）"
            }
        },
        "required": ["expense_claim_type_name"]
    }
)
def create_expense_claim_type(expense_claim_type_name, description=None, default_account=None):
    """创建费用类型"""
    expense_type = frappe.get_doc({
        "doctype": "Expense Claim Type",
        "expense_claim_type_name": expense_claim_type_name,
    })
    if description:
        expense_type.description = description
    if default_account:
        expense_type.default_account = default_account

    expense_type.insert(ignore_permissions=True)

    return {
        "doctype": "Expense Claim Type",
        "docname": expense_type.name,
        "expense_claim_type_name": expense_claim_type_name,
    }


@register_tool(
    name="list_expense_claim_types",
    description="查询费用报销类型列表",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_expense_claim_types(keyword=None, limit=20):
    """列出费用类型"""
    filters = {"disabled": 0}

    types = frappe.get_all(
        "Expense Claim Type",
        filters=filters,
        or_filters=[
            ["name", "like", f"%{keyword}%"] if keyword else None,
            ["expense_claim_type_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else [],
        fields=["name", "expense_claim_type_name", "description"],
        limit=limit,
    )

    return {
        "expense_types": types,
        "count": len(types),
    }


@register_tool(
    name="create_expense_claim",
    description="创建费用报销单。需要员工、费用明细。",
    parameters={
        "type": "object",
        "properties": {
            "employee": {
                "type": "string",
                "description": "员工姓名或编码"
            },
            "expenses": {
                "type": "array",
                "description": "费用明细列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "expense_type": {"type": "string", "description": "费用类型"},
                        "amount": {"type": "number", "description": "金额"},
                        "description": {"type": "string", "description": "说明（可选）"}
                    },
                    "required": ["expense_type", "amount"]
                }
            },
            "posting_date": {
                "type": "string",
                "description": "报销日期（YYYY-MM-DD，默认今天）"
            },
            "remarks": {
                "type": "string",
                "description": "备注（可选）"
            }
        },
        "required": ["employee", "expenses"]
    }
)
def create_expense_claim(employee, expenses, posting_date=None, remarks=None):
    """创建费用报销单"""
    # 设置日期
    if not posting_date:
        posting_date = frappe.utils.today()

    # 构建费用明细
    expense_items = []
    for exp in expenses:
        expense_items.append({
            "expense_type": exp["expense_type"],
            "amount": exp["amount"],
            "description": exp.get("description", ""),
        })

    # 创建报销单
    claim = frappe.get_doc({
        "doctype": "Expense Claim",
        "employee": employee,
        "posting_date": posting_date,
        "expenses": expense_items,
    })
    if remarks:
        claim.remarks = remarks

    claim.insert(ignore_permissions=True)

    return {
        "doctype": "Expense Claim",
        "docname": claim.name,
        "employee": employee,
        "total_amount": claim.total_claimed_amount,
        "status": claim.status,
    }