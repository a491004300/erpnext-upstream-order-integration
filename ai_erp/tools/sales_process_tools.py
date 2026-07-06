"""销售流程工具 - 完整的销售开单、开票、收款流程"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="create_payment_entry",
    description="创建收款凭证/付款凭证（Payment Entry）。用于客户收款或供应商付款。",
    parameters={
        "type": "object",
        "properties": {
            "payment_type": {
                "type": "string",
                "description": "付款类型：Receive（收款）或 Pay（付款），默认Receive"
            },
            "party_type": {
                "type": "string",
                "description": "往来方类型：Customer（客户）或 Supplier（供应商）"
            },
            "party": {
                "type": "string",
                "description": "往来方名称（客户名称或供应商名称）"
            },
            "paid_amount": {
                "type": "number",
                "description": "付款金额"
            },
            "paid_from": {
                "type": "string",
                "description": "付款方科目（收款时填客户的应收科目，可留空自动获取）"
            },
            "paid_to": {
                "type": "string",
                "description": "收款方科目/银行账户（如现金、银行存款，可留空自动获取默认账户）"
            },
            "reference_no": {
                "type": "string",
                "description": "交易参考号（可选）"
            },
            "reference_date": {
                "type": "string",
                "description": "交易日期（YYYY-MM-DD格式，可选，默认今天）"
            },
            "remarks": {
                "type": "string",
                "description": "备注（可选）"
            }
        },
        "required": ["party_type", "party", "paid_amount"]
    }
)
def create_payment_entry(payment_type=None, party_type=None, party=None, paid_amount=None,
                         paid_from=None, paid_to=None, reference_no=None,
                         reference_date=None, remarks=None):
    """创建付款凭证

    关键业务逻辑：
    - Pay（付款给供应商）：paid_from=银行账户(资产减少)，paid_to=应付账款(负债减少)
    - Receive（收到客户款）：paid_from=应收账款(资产减少)，paid_to=银行账户(资产增加)
    - 之前bug：Pay类型时paid_to未设置导致"未知错误"；paid_from/paid_to逻辑反了
    """
    try:
        # 参数校验
        if not paid_amount or paid_amount <= 0:
            return {"success": False, "error": "付款金额必须大于0"}
        if not party_type or not party:
            return {"success": False, "error": "party_type和party参数必填"}

        # 默认值
        if not payment_type:
            payment_type = "Receive" if party_type == "Customer" else "Pay"
        if not reference_date:
            reference_date = frappe.utils.today()

        # 获取默认公司
        company = frappe.db.get_single_value("Global Defaults", "default_company")
        if not company:
            return {"success": False, "error": "请先在系统中设置默认公司"}

        # 智能设置paid_from和paid_to（关键修复）
        if payment_type == "Pay":
            # 付款给供应商：从银行/现金账户付到应付账款
            if not paid_from:
                # 优先找银行账户科目，退而求其次找现金账户
                paid_from = _get_default_bank_account(company) or _get_default_cash_account(company)
            if not paid_to:
                # paid_to=应付账款科目（Company的default_payable_account）
                paid_to = frappe.db.get_value("Company", company, "default_payable_account")
        else:  # Receive
            # 收到客户款：从应收账款收到银行/现金账户
            if not paid_from:
                # paid_from=应收账款科目（Company的default_receivable_account）
                paid_from = frappe.db.get_value("Company", company, "default_receivable_account")
            if not paid_to:
                paid_to = _get_default_bank_account(company) or _get_default_cash_account(company)

        if not paid_from:
            return {"success": False, "error": f"无法确定付款方科目(paid_from)，请手动指定"}
        if not paid_to:
            return {"success": False, "error": f"无法确定收款方科目(paid_to)，请手动指定"}

        # 构建付款凭证
        pe = frappe.get_doc({
            "doctype": "Payment Entry",
            "payment_type": payment_type,
            "party_type": party_type,
            "party": party,
            "company": company,
            "paid_amount": paid_amount,
            "received_amount": paid_amount,
            "paid_from": paid_from,
            "paid_to": paid_to,
            "posting_date": reference_date,
            "reference_no": reference_no or f"PAY-{frappe.utils.today().replace('-', '')}",
            "reference_date": reference_date,
            "remarks": remarks,
        })

        pe.insert(ignore_permissions=True)

        return {
            "success": True,
            "result": {
                "doctype": "Payment Entry",
                "docname": pe.name,
                "payment_type": payment_type,
                "party_type": party_type,
                "party": party,
                "paid_amount": paid_amount,
                "status": pe.status,
                "paid_from": paid_from,
                "paid_to": paid_to,
                "message": "付款凭证创建成功",
            },
        }
    except Exception as e:
        # 关键修复：str(e)可能为空字符串（某些Frappe异常），用repr(e)+traceback确保不丢失错误
        import traceback as _tb
        error_msg = str(e) or repr(e) or "未知错误"
        frappe.log_error(
            title="create_payment_entry failed",
            message=f"args: payment_type={payment_type}, party_type={party_type}, party={party}, paid_amount={paid_amount}, paid_from={paid_from}, paid_to={paid_to}\nerror: {repr(e)}\ntraceback: {_tb.format_exc()}",
        )
        return {"success": False, "error": error_msg}


def _get_default_bank_account(company):
    """获取公司默认银行账户科目（不是Bank Account记录，而是Account科目）

    查找account_type=Bank且is_group=0的科目，优先取default银行账户
    """
    # 优先从Company的default_bank_account字段取
    default_bank = frappe.db.get_value("Company", company, "default_bank_account")
    if default_bank:
        return default_bank
    # 退而求其次：找任意Bank类型的非父级科目
    return frappe.db.get_value(
        "Account",
        {"account_type": "Bank", "is_group": 0, "company": company, "disabled": 0},
        "name",
    )


@register_tool(
    name="create_sales_invoice",
    description="创建销售发票（Sales Invoice）。用于给客户开票，确认收入。",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称"
            },
            "items": {
                "type": "array",
                "description": "商品明细列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "数量"},
                        "rate": {"type": "number", "description": "单价（可选）"},
                        "warehouse": {"type": "string", "description": "仓库（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "due_date": {
                "type": "string",
                "description": "到期日期（YYYY-MM-DD格式，可选，默认今天）"
            },
            "posting_date": {
                "type": "string",
                "description": "记账日期（YYYY-MM-DD格式，可选，默认今天）"
            }
        },
        "required": ["customer", "items"]
    }
)
def create_sales_invoice(customer, items, due_date=None, posting_date=None):
    """创建销售发票"""
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先设置默认公司")
    
    if not posting_date:
        posting_date = frappe.utils.today()
    if not due_date:
        due_date = frappe.utils.today()
    
    # 获取默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    if not default_warehouse:
        wh = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
        if wh:
            default_warehouse = wh[0].name
    
    # 构建发票明细
    invoice_items = []
    for item in items:
        invoice_item = {
            "item_code": item["item_code"],
            "qty": item["qty"],
            "warehouse": item.get("warehouse") or default_warehouse,
        }
        if item.get("rate"):
            invoice_item["rate"] = item["rate"]
        invoice_items.append(invoice_item)
    
    # 创建销售发票
    si = frappe.get_doc({
        "doctype": "Sales Invoice",
        "customer": customer,
        "company": company,
        "posting_date": posting_date,
        "due_date": due_date,
        "items": invoice_items,
        "update_stock": 1,  # 自动更新库存
    })
    
    si.insert(ignore_permissions=True)
    
    return {
        "doctype": "Sales Invoice",
        "docname": si.name,
        "customer": customer,
        "grand_total": si.grand_total,
        "status": si.status,
        "items": [
            {
                "item_code": item.item_code,
                "item_name": item.item_name,
                "qty": item.qty,
                "rate": item.rate,
                "amount": item.amount,
            }
            for item in si.items
        ],
    }


@register_tool(
    name="quick_sale",
    description="快速销售开单：一条龙创建销售订单+销售发票+收款凭证。适用于现销场景。",
    parameters={
        "type": "object",
        "properties": {
            "customer": {
                "type": "string",
                "description": "客户名称（必须是系统中已存在的客户）"
            },
            "items": {
                "type": "array",
                "description": "商品明细列表",
                "items": {
                    "type": "object",
                    "properties": {
                        "item_code": {"type": "string", "description": "商品编码"},
                        "qty": {"type": "number", "description": "数量"},
                        "rate": {"type": "number", "description": "单价（可选）"}
                    },
                    "required": ["item_code", "qty"]
                }
            },
            "payment_account": {
                "type": "string",
                "description": "收款账户（如现金、银行存款等，可留空使用默认现金账户）"
            },
            "delivery_date": {
                "type": "string",
                "description": "交货日期（YYYY-MM-DD格式，可选，默认今天）"
            }
        },
        "required": ["customer", "items"]
    }
)
def quick_sale(customer, items, payment_account=None, delivery_date=None):
    """快速销售：创建销售订单+销售发票+收款凭证"""
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        frappe.throw("请先设置默认公司")
    
    if not delivery_date:
        delivery_date = frappe.utils.today()
    
    results = {}
    
    # 1. 创建销售订单
    from ai_erp.tools.sales_order_tools import create_sales_order
    so_result = create_sales_order(customer, items, delivery_date)
    results["sales_order"] = so_result
    
    # 2. 提交销售订单
    so = frappe.get_doc("Sales Order", so_result["docname"])
    so.submit()
    results["sales_order"]["submitted"] = True
    
    # 3. 创建销售发票（从销售订单创建）
    si = frappe.get_doc({
        "doctype": "Sales Invoice",
        "customer": customer,
        "company": company,
        "posting_date": frappe.utils.today(),
        "due_date": frappe.utils.today(),
        "items": [
            {
                "item_code": item.item_code,
                "qty": item.qty,
                "rate": item.rate,
                "warehouse": item.warehouse,
                "sales_order": so_result["docname"],
                "so_detail": item.name,
            }
            for item in so.items
        ],
        "update_stock": 1,
    })
    si.insert(ignore_permissions=True)
    si.submit()  # 提交发票
    
    results["sales_invoice"] = {
        "doctype": "Sales Invoice",
        "docname": si.name,
        "grand_total": si.grand_total,
        "status": si.status,
    }
    
    # 4. 创建收款凭证
    total_amount = si.grand_total
    
    # 获取默认收款账户
    if not payment_account:
        payment_account = _get_default_cash_account(company)
    
    # 获取应收科目
    receivable_account = frappe.db.get_value(
        "Company", company, "default_receivable_account"
    )
    
    pe = frappe.get_doc({
        "doctype": "Payment Entry",
        "payment_type": "Receive",
        "party_type": "Customer",
        "party": customer,
        "company": company,
        "paid_amount": total_amount,
        "received_amount": total_amount,
        "paid_from": receivable_account,
        "paid_to": payment_account,
        "posting_date": frappe.utils.today(),
        "reference_no": si.name,
        "reference_date": frappe.utils.today(),
        "references": [
            {
                "reference_doctype": "Sales Invoice",
                "reference_name": si.name,
                "allocated_amount": total_amount,
            }
        ],
    })
    pe.insert(ignore_permissions=True)
    pe.submit()  # 提交收款凭证
    
    results["payment_entry"] = {
        "doctype": "Payment Entry",
        "docname": pe.name,
        "paid_amount": total_amount,
        "status": pe.status,
    }
    
    results["summary"] = {
        "customer": customer,
        "total_amount": total_amount,
        "sales_order": so_result["docname"],
        "sales_invoice": si.name,
        "payment_entry": pe.name,
        "items_count": len(items),
    }
    
    return results


def _get_default_cash_account(company):
    """获取默认的现金账户"""
    # 先找"现金"账户
    cash_accounts = frappe.get_all(
        "Account",
        filters={
            "company": company,
            "disabled": 0,
            "account_type": "Cash",
            "is_group": 0,
        },
        fields=["name"],
        limit=1,
    )
    if cash_accounts:
        return cash_accounts[0].name
    
    # 再找名称包含"现金"的账户
    cash_accounts = frappe.get_all(
        "Account",
        filters={
            "company": company,
            "disabled": 0,
            "is_group": 0,
            "account_name": ["like", "%现金%"],
        },
        fields=["name"],
        limit=1,
    )
    if cash_accounts:
        return cash_accounts[0].name
    
    # 最后找第一个银行类账户
    bank_accounts = frappe.get_all(
        "Account",
        filters={
            "company": company,
            "disabled": 0,
            "account_type": "Bank",
            "is_group": 0,
        },
        fields=["name"],
        limit=1,
    )
    if bank_accounts:
        return bank_accounts[0].name
    
    return None
