"""财务报表工具 - 查询资产负债表、利润表、试算平衡表

基于ERPNext原生的GL Entry（总账凭证）数据，按科目类型汇总生成三大财务报表。
所有金额单位与本位币一致，结果保留2位小数。
"""

import frappe
from ai_erp.ai.tool_registry import register_tool


def _get_default_company():
    """获取系统默认公司

    Returns:
        str: 默认公司名称
    """
    return frappe.db.get_single_value("Global Defaults", "default_company")


def _round_amount(value):
    """金额保留2位小数

    Args:
        value: 数值或None

    Returns:
        float: 保留2位小数的数值，None时返回0.0
    """
    # 提前返回：空值处理
    if value is None:
        return 0.0
    return round(float(value), 2)


@register_tool(
    name="get_balance_sheet",
    description="查询资产负债表（Balance Sheet）。返回资产、负债、权益三大类的科目余额汇总。基于ERPNext原生的financial_statements模块，通过汇总GL Entry按account_type分类计算。",
    parameters={
        "type": "object",
        "properties": {
            "company": {
                "type": "string",
                "description": "公司名称（可选，默认取系统默认公司）"
            },
            "from_date": {
                "type": "string",
                "description": "开始日期（可选，格式YYYY-MM-DD）"
            },
            "to_date": {
                "type": "string",
                "description": "结束日期（可选，格式YYYY-MM-DD，默认今天）"
            }
        },
        "required": []
    }
)
def get_balance_sheet(company=None, from_date=None, to_date=None):
    """查询资产负债表

    汇总截至to_date的资产、负债、权益类科目余额：
    - 资产(Asset)：借方-贷方（借方余额为正常）
    - 负债(Liability)：贷方-借方（贷方余额为正常）
    - 权益(Equity)：贷方-借方（贷方余额为正常）
    """
    try:
        # 获取默认公司
        if not company:
            company = _get_default_company()
        if not company:
            return {"success": False, "error": "未设置默认公司，请传入company参数或先在系统中设置默认公司"}

        # 设置结束日期默认值为今天
        if not to_date:
            to_date = frappe.utils.today()

        # 构建日期过滤条件
        date_conditions = ""
        sql_params = [company]
        if from_date:
            date_conditions += " AND g.posting_date >= %s"
            sql_params.append(from_date)
        date_conditions += " AND g.posting_date <= %s"
        sql_params.append(to_date)

        # 查询资产类科目余额合计（借方-贷方）
        assets_sql = """
            SELECT COALESCE(SUM(g.debit - g.credit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Asset'
        """ + date_conditions
        assets_total = frappe.db.sql(assets_sql, sql_params)[0][0]

        # 查询负债类科目余额合计（贷方-借方）
        liabilities_sql = """
            SELECT COALESCE(SUM(g.credit - g.debit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Liability'
        """ + date_conditions
        liabilities_total = frappe.db.sql(liabilities_sql, sql_params)[0][0]

        # 查询权益类科目余额合计（贷方-借方）
        equity_sql = """
            SELECT COALESCE(SUM(g.credit - g.debit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Equity'
        """ + date_conditions
        equity_total = frappe.db.sql(equity_sql, sql_params)[0][0]

        # 金额保留2位小数
        result = {
            "assets": _round_amount(assets_total),
            "liabilities": _round_amount(liabilities_total),
            "equity": _round_amount(equity_total),
            "as_of_date": to_date,
        }

        return {"success": True, "result": result}

    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="get_profit_and_loss_statement",
    description="查询利润表（Profit and Loss Statement）。返回收入、成本、费用、毛利润、净利润。基于ERPNext原生功能，通过汇总GL Entry按account_type分类计算。",
    parameters={
        "type": "object",
        "properties": {
            "company": {
                "type": "string",
                "description": "公司名称（可选，默认取系统默认公司）"
            },
            "from_date": {
                "type": "string",
                "description": "开始日期（可选，格式YYYY-MM-DD，默认当年1月1日）"
            },
            "to_date": {
                "type": "string",
                "description": "结束日期（可选，格式YYYY-MM-DD，默认今天）"
            }
        },
        "required": []
    }
)
def get_profit_and_loss_statement(company=None, from_date=None, to_date=None):
    """查询利润表

    汇总from_date至to_date期间的损益类科目发生额：
    - 收入(Income)：贷方-借方
    - 销售成本(Cost of Goods Sold)：借方-贷方
    - 费用(Expense)：借方-贷方
    - 毛利润 = 收入 - 销售成本
    - 净利润 = 毛利润 - 费用
    """
    try:
        # 获取默认公司
        if not company:
            company = _get_default_company()
        if not company:
            return {"success": False, "error": "未设置默认公司，请传入company参数或先在系统中设置默认公司"}

        # 设置日期默认值：to_date默认今天，from_date默认当年1月1日
        if not to_date:
            to_date = frappe.utils.today()
        if not from_date:
            from_date = f"{frappe.utils.getdate(to_date).year}-01-01"

        # 查询收入类科目发生额合计（贷方-借方）
        revenue_sql = """
            SELECT COALESCE(SUM(g.credit - g.debit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Income'
              AND g.posting_date >= %s AND g.posting_date <= %s
        """
        revenue = frappe.db.sql(revenue_sql, [company, from_date, to_date])[0][0]

        # 查询销售成本类科目发生额合计（借方-贷方）
        cogs_sql = """
            SELECT COALESCE(SUM(g.debit - g.credit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Cost of Goods Sold'
              AND g.posting_date >= %s AND g.posting_date <= %s
        """
        cogs = frappe.db.sql(cogs_sql, [company, from_date, to_date])[0][0]

        # 查询费用类科目发生额合计（借方-贷方）
        expenses_sql = """
            SELECT COALESCE(SUM(g.debit - g.credit), 0) AS total
            FROM `tabGL Entry` g
            INNER JOIN `tabAccount` a ON a.name = g.account
            WHERE g.company = %s AND a.account_type = 'Expense'
              AND g.posting_date >= %s AND g.posting_date <= %s
        """
        expenses = frappe.db.sql(expenses_sql, [company, from_date, to_date])[0][0]

        # 计算毛利润 = 收入 - 销售成本
        gross_profit = float(revenue) - float(cogs)

        # 计算净利润 = 毛利润 - 费用
        net_profit = gross_profit - float(expenses)

        # 金额保留2位小数
        result = {
            "revenue": _round_amount(revenue),
            "cost_of_goods_sold": _round_amount(cogs),
            "gross_profit": _round_amount(gross_profit),
            "expenses": _round_amount(expenses),
            "net_profit": _round_amount(net_profit),
            "period": f"{from_date} 至 {to_date}",
        }

        return {"success": True, "result": result}

    except Exception as e:
        return {"success": False, "error": str(e)}


@register_tool(
    name="get_trial_balance",
    description="查询试算平衡表（Trial Balance）。返回各科目的借方合计、贷方合计、余额。基于ERPNext原生功能，通过联表查询Account与GL Entry高效计算。",
    parameters={
        "type": "object",
        "properties": {
            "company": {
                "type": "string",
                "description": "公司名称（可选，默认取系统默认公司）"
            },
            "from_date": {
                "type": "string",
                "description": "开始日期（可选，格式YYYY-MM-DD）"
            },
            "to_date": {
                "type": "string",
                "description": "结束日期（可选，格式YYYY-MM-DD，默认今天）"
            }
        },
        "required": []
    }
)
def get_trial_balance(company=None, from_date=None, to_date=None):
    """查询试算平衡表

    联表查询Account与GL Entry，按科目汇总借方、贷方、余额。
    仅返回有发生额（借方或贷方不为0）的非分组科目。
    """
    try:
        # 获取默认公司
        if not company:
            company = _get_default_company()
        if not company:
            return {"success": False, "error": "未设置默认公司，请传入company参数或先在系统中设置默认公司"}

        # 设置结束日期默认值为今天
        if not to_date:
            to_date = frappe.utils.today()

        # 构建日期过滤条件（在JOIN中过滤GL Entry的posting_date）
        date_conditions = ""
        sql_params = [company]
        if from_date:
            date_conditions += " AND g.posting_date >= %s"
            sql_params.append(from_date)
        date_conditions += " AND g.posting_date <= %s"
        sql_params.append(to_date)
        # company参数在WHERE中再次使用
        sql_params.append(company)

        # 联表查询：Account LEFT JOIN GL Entry，按科目汇总借贷方（含日期过滤）
        trial_balance_sql = """
            SELECT a.name AS account, a.account_type,
                   COALESCE(SUM(g.debit), 0) AS debit,
                   COALESCE(SUM(g.credit), 0) AS credit,
                   COALESCE(SUM(g.debit - g.credit), 0) AS balance
            FROM `tabAccount` a
            LEFT JOIN `tabGL Entry` g
                ON g.account = a.name AND g.company = %s""" + date_conditions + """
            WHERE a.company = %s AND a.is_group = 0
            GROUP BY a.name, a.account_type
            HAVING debit != 0 OR credit != 0
            ORDER BY a.name
        """

        accounts = frappe.db.sql(trial_balance_sql, sql_params, as_dict=True)

        # 构建科目列表并保留2位小数
        accounts_list = []
        total_debit = 0.0
        total_credit = 0.0
        for acc in accounts:
            debit = _round_amount(acc.get("debit"))
            credit = _round_amount(acc.get("credit"))
            balance = _round_amount(acc.get("balance"))
            accounts_list.append({
                "account": acc.get("account"),
                "account_type": acc.get("account_type"),
                "debit": debit,
                "credit": credit,
                "balance": balance,
            })
            total_debit += debit
            total_credit += credit

        # 金额保留2位小数
        result = {
            "accounts": accounts_list,
            "total_debit": _round_amount(total_debit),
            "total_credit": _round_amount(total_credit),
            "as_of_date": to_date,
        }

        return {"success": True, "result": result}

    except Exception as e:
        return {"success": False, "error": str(e)}
