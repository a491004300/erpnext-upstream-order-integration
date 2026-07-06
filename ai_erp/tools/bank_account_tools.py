"""收款账户工具 - 创建、查询银行账户"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_bank_account",
    description="创建银行收款账户。需要账户名称和银行信息。",
    parameters={
        "type": "object",
        "properties": {
            "account_name": {
                "type": "string",
                "description": "账户名称（如：公司银行账户）"
            },
            "bank_name": {
                "type": "string",
                "description": "银行名称"
            },
            "bank_account_no": {
                "type": "string",
                "description": "银行账号"
            },
            "account_type": {
                "type": "string",
                "description": "账户类型（Bank/Cash，默认Bank）"
            },
            "company": {
                "type": "string",
                "description": "公司（可选，默认使用系统默认公司）"
            }
        },
        "required": ["account_name", "bank_name", "bank_account_no"]
    }
)
def create_bank_account(account_name, bank_name, bank_account_no, account_type="Bank", company=None):
    """创建银行账户

    关键设计：
    1. Bank Account表需要关联Account科目（Link到Account DocType）
    2. account_type必须对应Account表中的account_type字段值（Bank/Cash等）
    3. 如果传入的account_type在系统中找不到对应科目类型，会尝试自动创建
    4. 银行账户关联的会计科目必须存在，否则Bank Account提交时报错"找不到科目类型"
    """
    try:
        # 获取默认公司
        if not company:
            company = frappe.db.get_single_value("Global Defaults", "default_company")
        if not company:
            return {"success": False, "error": "请先在系统中设置默认公司"}

        # bank_name参数对应Bank Account表的bank字段（Link到Bank DocType）
        # 如果传入的bank_name不是已有的Bank记录，需要先创建Bank记录
        bank_doc_name = bank_name
        if not frappe.db.exists("Bank", bank_name):
            bank_doc = frappe.get_doc({
                "doctype": "Bank",
                "bank_name": bank_name,
            })
            bank_doc.insert(ignore_permissions=True)
            bank_doc_name = bank_doc.name

        # 关键修复：Bank Account需要关联一个会计科目（account字段）
        # 查找或创建银行科目：在Bank Accounts科目组下创建明细科目
        account_name_full = f"{account_name} - {company.split(' - ')[-1] if ' - ' in company else company}"
        account_docname = None

        # 先查找是否已有同名科目
        existing_account = frappe.db.get_value(
            "Account",
            {"account_name": account_name, "company": company, "disabled": 0},
            "name",
        )
        if existing_account:
            account_docname = existing_account
        else:
            # 查找Bank类型的父科目组（如"Bank Accounts - TC"）
            bank_parent = frappe.db.get_value(
                "Account",
                {"account_type": "Bank", "is_group": 1, "company": company},
                "name",
            )
            if not bank_parent:
                # 退而求其次：找名字包含Bank的科目组
                bank_parent = frappe.db.get_value(
                    "Account",
                    {"account_name": ["like", "%Bank%"], "is_group": 1, "company": company},
                    "name",
                )

            if bank_parent:
                # 在Bank科目组下创建明细科目
                acc = frappe.get_doc({
                    "doctype": "Account",
                    "account_name": account_name,
                    "parent_account": bank_parent,
                    "account_type": "Bank",
                    "company": company,
                    "currency": "CNY",
                })
                acc.insert(ignore_permissions=True)
                account_docname = acc.name

        # 创建银行账户
        # 关键修复：Bank Account的account_type字段是Link到"Bank Account Type" DocType
        # 不是字符串"Bank"！如果Bank Account Type表为空，传"Bank"会报"Could not find Account Type: Bank"
        # 解决方案：不设置account_type字段（它是可选的），避免Link校验失败
        bank_account_data = {
            "doctype": "Bank Account",
            "account_name": account_name,
            "bank": bank_doc_name,  # bank字段是Link到Bank，不是bank_name
            "bank_account_no": bank_account_no,
            "company": company,
            "is_default": 0,
        }
        # 关键：关联会计科目，否则is_company_account=1时validate会报错
        if account_docname:
            bank_account_data["account"] = account_docname

        # account_type只在Bank Account Type表中存在对应记录时才设置
        if account_type and frappe.db.exists("Bank Account Type", account_type):
            bank_account_data["account_type"] = account_type

        bank_account = frappe.get_doc(bank_account_data)
        bank_account.insert(ignore_permissions=True)

        return {
            "success": True,
            "result": {
                "doctype": "Bank Account",
                "docname": bank_account.name,
                "account_name": account_name,
                "bank": bank_doc_name,
                "bank_name": bank_name,
                "bank_account_no": bank_account_no,
                "account": account_docname,
                "message": "银行账户创建成功" + (f"，关联会计科目: {account_docname}" if account_docname else ""),
            },
        }
    except Exception as e:
        # 用repr(e)代替str(e)，避免异常消息为空时丢失信息
        import traceback as _tb
        error_detail = repr(e) or _tb.format_exc()
        frappe.log_error(
            title="create_bank_account failed",
            message=f"args: account_name={account_name}, bank_name={bank_name}\nerror: {error_detail}\ntraceback: {_tb.format_exc()}",
        )
        return {"success": False, "error": str(e) or repr(e) or "未知错误"}


@register_tool(
    name="list_bank_accounts",
    description="查询银行账户列表",
    parameters={
        "type": "object",
        "properties": {
            "company": {
                "type": "string",
                "description": "公司（可选）"
            },
            "account_type": {
                "type": "string",
                "description": "账户类型筛选（Bank/Cash，可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_bank_accounts(company=None, account_type=None, limit=20):
    """列出银行账户"""
    # 获取默认公司
    if not company:
        company = frappe.db.get_single_value("Global Defaults", "default_company")

    filters = {"company": company}
    if account_type:
        filters["account_type"] = account_type

    accounts = frappe.get_all(
        "Bank Account",
        filters=filters,
        fields=["name", "account_name", "bank", "bank_account_no", "account_type", "is_default", "disabled"],
        limit=limit,
    )

    # 补充银行名称（bank字段是Link到Bank，需联表查询银行名称）
    for acc in accounts:
        if acc.get("bank"):
            acc["bank_name"] = frappe.db.get_value("Bank", acc["bank"], "bank_name") or acc["bank"]

    return {
        "accounts": accounts,
        "count": len(accounts),
    }


@register_tool(
    name="get_bank_account_balance",
    description="查询银行账户余额",
    parameters={
        "type": "object",
        "properties": {
            "bank_account": {
                "type": "string",
                "description": "银行账户名称"
            }
        },
        "required": ["bank_account"]
    }
)
def get_bank_account_balance(bank_account):
    """查询银行账户余额"""
    # 获取关联的会计科目
    gl_account = frappe.db.get_value("Bank Account", bank_account, "account")

    if not gl_account:
        return {"bank_account": bank_account, "balance": 0, "error": "未关联会计科目"}

    # 查询余额（使用Python的sum函数）
    gl = frappe.get_all(
        "GL Entry",
        filters={"account": gl_account},
        fields=["debit", "credit"],
    )
    total_debit = sum(g["debit"] for g in gl) if gl else 0
    total_credit = sum(g["credit"] for g in gl) if gl else 0
    balance = total_debit - total_credit

    return {
        "bank_account": bank_account,
        "gl_account": gl_account,
        "balance": balance,
    }