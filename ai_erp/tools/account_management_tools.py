"""会计科目管理工具 - 创建、查询、修改会计科目"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_account",
    description="创建会计科目。需要科目名称、科目类型、父科目。",
    parameters={
        "type": "object",
        "properties": {
            "account_name": {
                "type": "string",
                "description": "科目名称"
            },
            "account_type": {
                "type": "string",
                "description": "科目类型：Asset（资产）、Liability（负债）、Income（收入）、Expense（费用）、Equity（权益）、Receivable（应收）、Payable（应付）"
            },
            "parent_account": {
                "type": "string",
                "description": "父科目名称（可选，默认使用对应类型的根科目）"
            },
            "account_number": {
                "type": "string",
                "description": "科目编码（可选）"
            },
            "company": {
                "type": "string",
                "description": "公司（可选，默认使用系统默认公司）"
            },
            "is_group": {
                "type": "boolean",
                "description": "是否为分组科目（默认False）"
            }
        },
        "required": ["account_name", "account_type"]
    }
)
def create_account(account_name, account_type, parent_account=None, account_number=None, company=None, is_group=False):
    """创建会计科目"""
    # 获取默认公司
    if not company:
        company = frappe.db.get_single_value("Global Defaults", "default_company")

    # 如果没有指定父科目，根据科目类型查找根科目
    if not parent_account:
        root_accounts = {
            "Asset": "资产",
            "Liability": "负债",
            "Income": "收入",
            "Expense": "费用",
            "Equity": "权益",
            "Receivable": "应收账款",
            "Payable": "应付账款",
        }
        parent_account = frappe.db.get_value(
            "Account",
            {"company": company, "account_type": root_accounts.get(account_type, "Asset"), "is_group": 1},
            "name",
        )

    # 创建科目
    account = frappe.get_doc({
        "doctype": "Account",
        "account_name": account_name,
        "account_type": account_type,
        "parent_account": parent_account,
        "company": company,
        "is_group": is_group,
    })
    if account_number:
        account.account_number = account_number

    account.insert(ignore_permissions=True)

    return {
        "doctype": "Account",
        "docname": account.name,
        "account_name": account_name,
        "account_type": account_type,
        "parent_account": parent_account,
    }


@register_tool(
    name="update_account",
    description="修改会计科目信息。需要科目名称或编码，其他字段可选修改。",
    parameters={
        "type": "object",
        "properties": {
            "account": {
                "type": "string",
                "description": "科目名称或编码"
            },
            "new_name": {
                "type": "string",
                "description": "新科目名称（可选）"
            },
            "account_type": {
                "type": "string",
                "description": "科目类型（可选）"
            },
            "account_number": {
                "type": "string",
                "description": "科目编码（可选）"
            },
            "disabled": {
                "type": "boolean",
                "description": "是否禁用（可选）"
            }
        },
        "required": ["account"]
    }
)
def update_account(account, new_name=None, account_type=None, account_number=None, disabled=None):
    """修改会计科目"""
    acc = frappe.get_doc("Account", account)

    if new_name:
        acc.account_name = new_name
    if account_type:
        acc.account_type = account_type
    if account_number:
        acc.account_number = account_number
    if disabled is not None:
        acc.disabled = disabled

    acc.save(ignore_permissions=True)

    return {
        "doctype": "Account",
        "docname": acc.name,
        "account_name": acc.account_name,
        "updated": True,
    }


@register_tool(
    name="list_accounts",
    description="列出会计科目，可按类型、名称筛选",
    parameters={
        "type": "object",
        "properties": {
            "account_type": {
                "type": "string",
                "description": "科目类型筛选（可选）"
            },
            "keyword": {
                "type": "string",
                "description": "搜索关键词（可选）"
            },
            "is_group": {
                "type": "boolean",
                "description": "是否只显示分组科目（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认50）"
            }
        },
        "required": []
    }
)
def list_accounts(account_type=None, keyword=None, is_group=None, limit=50):
    """列出会计科目"""
    company = frappe.db.get_single_value("Global Defaults", "default_company")

    filters = {"company": company, "disabled": 0}
    if account_type:
        filters["account_type"] = account_type
    if is_group is not None:
        filters["is_group"] = is_group

    accounts = frappe.get_all(
        "Account",
        filters=filters,
        or_filters=[
            ["name", "like", f"%{keyword}%"] if keyword else None,
            ["account_name", "like", f"%{keyword}%"] if keyword else None,
        ] if keyword else [],
        fields=["name", "account_name", "account_type", "account_number", "is_group", "parent_account"],
        limit=limit,
    )

    return {
        "accounts": accounts,
        "count": len(accounts),
    }


@register_tool(
    name="get_account_tree",
    description="获取会计科目树形结构",
    parameters={
        "type": "object",
        "properties": {
            "parent_account": {
                "type": "string",
                "description": "父科目（可选，默认从根科目开始）"
            },
            "depth": {
                "type": "number",
                "description": "深度（默认2）"
            }
        },
        "required": []
    }
)
def get_account_tree(parent_account=None, depth=2):
    """获取科目树"""
    company = frappe.db.get_single_value("Global Defaults", "default_company")

    # 如果没有指定父科目，获取根科目
    if not parent_account:
        roots = frappe.get_all(
            "Account",
            {"company": company, "parent_account": "", "is_group": 1},
            ["name", "account_name", "account_type"],
        )
        return {"roots": roots, "count": len(roots)}

    # 获取子科目
    children = frappe.get_all(
        "Account",
        {"parent_account": parent_account},
        ["name", "account_name", "account_type", "is_group"],
    )

    return {
        "parent": parent_account,
        "children": children,
        "count": len(children),
    }