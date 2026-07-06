"""财务凭证工具 - 创建、查询会计凭证"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_journal_entry",
    description="创建会计凭证（Journal Entry），用于财务记账。创建后需要用户确认。",
    parameters={
        "type": "object",
        "properties": {
            "accounts": {
                "type": "array",
                "description": "会计科目明细列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "account": {"type": "string", "description": "会计科目"},
                        "debit": {"type": "number", "description": "借方金额（可选）"},
                        "credit": {"type": "number", "description": "贷方金额（可选）"},
                        "party_type": {"type": "string", "description": "往来方类型（可选，如Customer/Supplier）"},
                        "party": {"type": "string", "description": "往来方名称（可选）"},
                        "remarks": {"type": "string", "description": "备注（可选）"}
                    },
                    "required": ["account"]
                }
            },
            "posting_date": {
                "type": "string",
                "description": "记账日期（YYYY-MM-DD格式，默认今天）"
            },
            "user_remark": {
                "type": "string",
                "description": "凭证备注说明"
            }
        },
        "required": ["accounts"]
    }
)
def create_journal_entry(accounts, posting_date=None, user_remark=None):
    """创建会计凭证

    关键修复：
    1. debit/credit必须显式设为0（不能省略），否则Frappe报"借方与贷方不能同时为0"
    2. 应收/应付科目必须设置party_type和party，否则报"请为应收/应付科目输入往来类型和往来单位"
    3. 自动检测科目是否为往来科目，如果acc有party但没party_type，自动推断
    """
    try:
        # 参数校验
        if not accounts or len(accounts) < 2:
            return {"success": False, "error": "会计凭证至少需要2行明细（借贷平衡）"}

        # 获取默认公司
        company = frappe.db.get_single_value("Global Defaults", "default_company")
        if not company:
            return {"success": False, "error": "请先在系统中设置默认公司"}

        # 设置记账日期
        if not posting_date:
            posting_date = frappe.utils.today()

        # 构建科目明细
        entry_accounts = []
        for acc in accounts:
            entry_acc = {"account": acc["account"]}
            # 关键修复：AI可能传debit或debit_in_account_currency，两种都要接受
            # 同时设置debit和debit_in_account_currency（Frappe校验可能检查任一个）
            debit_val = float(acc.get("debit") or acc.get("debit_in_account_currency") or 0)
            credit_val = float(acc.get("credit") or acc.get("credit_in_account_currency") or 0)
            entry_acc["debit"] = debit_val
            entry_acc["credit"] = credit_val
            entry_acc["debit_in_account_currency"] = debit_val
            entry_acc["credit_in_account_currency"] = credit_val
            # 借贷不能同时为0
            if debit_val == 0 and credit_val == 0:
                return {"success": False, "error": f"科目 {acc['account']} 的借方和贷方都为0，必须至少设置debit或debit_in_account_currency中的一个"}

            # party_type和party设置（应收/应付科目必需）
            if acc.get("party_type"):
                entry_acc["party_type"] = acc["party_type"]
            if acc.get("party"):
                entry_acc["party"] = acc["party"]

            # 自动检测：如果科目是应收/应付类型且没设party，尝试从account_type推断
            if not entry_acc.get("party_type"):
                account_type = frappe.db.get_value("Account", acc["account"], "account_type")
                if account_type in ("Receivable", "Payable"):
                    entry_acc["party_type"] = "Customer" if account_type == "Receivable" else "Supplier"
                    if not entry_acc.get("party"):
                        return {
                            "success": False,
                            "error": f"科目 {acc['account']} 是{account_type}类型，必须提供party参数（客户/供应商名称）"
                        }

            if acc.get("remarks"):
                entry_acc["remarks"] = acc["remarks"]
            entry_accounts.append(entry_acc)

        # 创建凭证
        je = frappe.get_doc({
            "doctype": "Journal Entry",
            "voucher_type": "Journal Entry",
            "company": company,
            "posting_date": posting_date,
            "accounts": entry_accounts,
        })
        if user_remark:
            je.user_remark = user_remark

        je.insert(ignore_permissions=True)

        return {
            "success": True,
            "result": {
                "doctype": "Journal Entry",
                "docname": je.name,
                "total_debit": je.total_debit,
                "total_credit": je.total_credit,
                "status": je.docstatus,
                "accounts": [
                    {
                        "account": acc.account,
                        "debit": acc.debit,
                        "credit": acc.credit,
                    }
                    for acc in je.accounts
                ],
                "message": "会计凭证创建成功",
            },
        }
    except Exception as e:
        # 用repr(e)+traceback确保不丢失错误信息
        import traceback as _tb
        error_msg = str(e) or repr(e) or "未知错误"
        frappe.log_error(
            title="create_journal_entry failed",
            message=f"args: accounts={accounts}\nerror: {repr(e)}\ntraceback: {_tb.format_exc()}",
        )
        return {"success": False, "error": error_msg}


@register_tool(
    name="search_account",
    description="搜索会计科目，按名称或编码模糊搜索。返回字段：name(科目编码)、account_name(科目名称)、account_type(科目类型)、is_group(是否父级科目)、parent_account(上级科目)。限定当前公司。",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（科目名称或编码）"
            }
        },
        "required": ["keyword"]
    }
)
def search_account(keyword):
    """搜索会计科目"""
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")

    accounts = frappe.get_all(
        "Account",
        filters={"company": company, "disabled": 0},
        or_filters=[
            ["name", "like", f"%{keyword}%"],
            ["account_name", "like", f"%{keyword}%"],
        ],
        fields=["name", "account_name", "account_type", "parent_account"],
        limit=10,
    )

    return {
        "accounts": accounts,
        "count": len(accounts),
    }


@register_tool(
    name="get_account_balance",
    description="查询会计科目余额。返回字段：account(科目)、total_debit(借方合计)、total_credit(贷方合计)、balance(余额=借方-贷方)。支持可选的往来方筛选：party_type=Customer/Supplier + party=客户/供应商名称。正值表示借方余额（资产类），负值表示贷方余额（负债/收入类）。",
    parameters={
        "type": "object",
        "properties": {
            "account": {
                "type": "string",
                "description": "会计科目编码"
            },
            "party_type": {
                "type": "string",
                "description": "往来方类型（可选，如Customer/Supplier）"
            },
            "party": {
                "type": "string",
                "description": "往来方名称（可选）"
            }
        },
        "required": ["account"]
    }
)
def get_account_balance(account, party_type=None, party=None):
    """查询科目余额

    支持按往来方筛选：party_type=Customer/Supplier + party=客户/供应商名称
    返回借方合计、贷方合计、余额（借方-贷方）
    """
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")

    # 构建filters，加入可选的往来方筛选
    filters = {"account": account, "company": company}
    if party_type and party:
        filters["party_type"] = party_type
        filters["party"] = party

    # 查询余额（使用Python的sum函数）
    gl = frappe.get_all(
        "GL Entry",
        filters=filters,
        fields=["debit", "credit"],
    )

    total_debit = sum(g["debit"] for g in gl) if gl else 0
    total_credit = sum(g["credit"] for g in gl) if gl else 0

    # 计算余额（资产类科目借增贷减，负债类科目贷增借减）
    balance = total_debit - total_credit

    return {
        "account": account,
        "total_debit": total_debit,
        "total_credit": total_credit,
        "balance": balance,
        "party_type": party_type,
        "party": party,
    }


@register_tool(
    name="get_gl_entries",
    description="查询总账明细（GL Entry），支持按科目、往来方、日期区间筛选。返回字段：voucher_type(凭证类型)、voucher_no(凭证号)、account(科目)、party(往来方)、debit(借方)、credit(贷方)、posting_date(记账日期)、remarks(备注)",
    parameters={
        "type": "object",
        "properties": {
            "account": {
                "type": "string",
                "description": "会计科目（可选）"
            },
            "party_type": {
                "type": "string",
                "description": "往来方类型（可选）：Customer或Supplier"
            },
            "party": {
                "type": "string",
                "description": "往来方名称（可选，需配合party_type使用）"
            },
            "from_date": {
                "type": "string",
                "description": "开始日期（可选，格式YYYY-MM-DD）"
            },
            "to_date": {
                "type": "string",
                "description": "结束日期（可选，格式YYYY-MM-DD）"
            },
            "limit": {
                "type": "number",
                "description": "返回记录数（默认20）"
            }
        },
        "required": []
    }
)
def get_gl_entries(account=None, party_type=None, party=None, from_date=None, to_date=None, limit=20):
    """查询总账明细"""
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")

    filters = {"company": company}
    if account:
        filters["account"] = account
    if party_type and party:
        filters["party_type"] = party_type
        filters["party"] = party
    if from_date:
        filters["posting_date"] = [">=", from_date]
    if to_date:
        filters["posting_date"] = ["<=", to_date]

    entries = frappe.get_all(
        "GL Entry",
        filters=filters,
        fields=["name", "account", "party", "debit", "credit", "posting_date", "voucher_type", "voucher_no", "remarks"],
        order_by="posting_date desc, creation desc",
        limit=limit,
    )

    return {
        "entries": entries,
        "count": len(entries),
    }