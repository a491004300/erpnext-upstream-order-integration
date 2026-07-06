"""测试数据初始化 - 创建MVP测试所需的客户、商品、仓库等基础数据"""

import frappe


@frappe.whitelist(allow_guest=True)
def create_test_data():
    """创建测试数据：公司、客户、商品、仓库、价格表

    Returns:
        dict: 创建结果摘要
    """
    result = {
        "company": None,
        "customer": None,
        "item": None,
        "warehouse": None,
        "price_list": None,
        "stock": None,
        "errors": [],
    }

    # 第一步：创建公司（会自动创建客户组、销售地区、商品组等基础数据）
    result["company"] = _create_company()

    # 第二步：创建客户：张三超市
    result["customer"] = _create_customer()

    # 第三步：创建价格表：标准销售价格表
    result["price_list"] = _create_price_list()

    # 第四步：创建商品：矿泉水
    result["item"] = _create_item()

    # 第五步：创建仓库：主仓库
    result["warehouse"] = _create_warehouse()

    # 第六步：创建库存：为矿泉水添加库存
    result["stock"] = _create_stock()

    return result


def _create_company():
    """创建测试公司：测试公司

    Returns:
        str: 公司创建结果
    """
    company_name = "测试公司"

    # 检查公司是否已存在
    if frappe.db.exists("Company", company_name):
        return f"已存在: {company_name}"

    # 先创建缺失的Warehouse Type（ERPNext创建公司时需要）
    _create_warehouse_types()

    # 创建新公司（会自动创建客户组、销售地区、商品组、会计科目等基础数据）
    company = frappe.get_doc({
        "doctype": "Company",
        "company_name": company_name,
        "abbr": "TC",
        "default_currency": "CNY",
        "country": "China",
        "chart_of_accounts": "Standard",
        "domain": "Distribution",
    })
    company.insert(ignore_permissions=True)

    # 设置为默认公司
    frappe.db.set_single_value("Global Defaults", "default_company", company_name)
    frappe.db.set_single_value("Global Defaults", "current_fiscal_year", "2026")

    # 创建会计年度（库存操作需要）
    _create_fiscal_year(company_name)

    return f"已创建: {company_name} (并设为默认公司)"


def _create_fiscal_year(company):
    """创建2026会计年度

    Args:
        company: 公司名称
    """
    fy_name = "2026"

    # 检查会计年度是否已存在
    if frappe.db.exists("Fiscal Year", fy_name):
        return

    # 创建新会计年度
    fy = frappe.get_doc({
        "doctype": "Fiscal Year",
        "year": fy_name,
        "year_start_date": "2026-01-01",
        "year_end_date": "2026-12-31",
        "disabled": 0,
    })
    fy.insert(ignore_permissions=True)


def _create_warehouse_types():
    """创建缺失的Warehouse Type基础数据"""
    # ERPNext创建公司时需要的Warehouse Type
    warehouse_types = ["Transit"]

    for wt_name in warehouse_types:
        # 检查是否已存在
        if not frappe.db.exists("Warehouse Type", wt_name):
            # 用new_doc创建，设置__newname用于prompt命名的DocType
            wt = frappe.new_doc("Warehouse Type")
            wt.warehouse_type = wt_name
            # 设置__newname字段（prompt命名规则需要）
            if hasattr(wt, "__newname"):
                wt.__newname = wt_name
            # 用db_insert直接插入，绕过命名逻辑
            try:
                wt.insert(ignore_permissions=True)
            except Exception:
                # 如果insert失败，用db_insert直接插入
                frappe.db.sql(
                    "INSERT INTO `tabWarehouse Type` (name, creation, modified, modified_by, owner) "
                    "VALUES (%s, NOW(), NOW(), 'Administrator', 'Administrator')",
                    (wt_name,),
                )
                frappe.db.commit()


def _create_customer():
    """创建测试客户：张三超市

    Returns:
        str: 客户名称（已存在则返回现有客户）
    """
    customer_name = "张三超市"

    # 检查客户是否已存在
    if frappe.db.exists("Customer", customer_name):
        return f"已存在: {customer_name}"

    # 动态获取客户组和销售地区（必须是非Group类型）
    # 先获取根节点，然后创建子节点
    root_customer_group = (
        frappe.db.get_value("Customer Group", {"is_group": 1}, "name")
        or frappe.db.get_value("Customer Group", {}, "name")
    )
    root_territory = (
        frappe.db.get_value("Territory", {"is_group": 1}, "name")
        or frappe.db.get_value("Territory", {}, "name")
    )

    # 如果没有根客户组，创建一个
    if not root_customer_group:
        cg = frappe.get_doc({
            "doctype": "Customer Group",
            "customer_group_name": "所有客户组",
            "is_group": 1,
        })
        cg.insert(ignore_permissions=True)
        root_customer_group = cg.name

    # 如果没有根销售地区，创建一个
    if not root_territory:
        terr = frappe.get_doc({
            "doctype": "Territory",
            "territory_name": "所有地区",
            "is_group": 1,
        })
        terr.insert(ignore_permissions=True)
        root_territory = terr.name

    # 创建非Group的子客户组（Customer不能使用Group类型）
    customer_group = "零售客户"
    if not frappe.db.exists("Customer Group", customer_group):
        cg = frappe.get_doc({
            "doctype": "Customer Group",
            "customer_group_name": customer_group,
            "parent_customer_group": root_customer_group,
            "is_group": 0,
        })
        cg.insert(ignore_permissions=True)

    # 创建非Group的子销售地区
    territory = "中国"
    if not frappe.db.exists("Territory", territory):
        terr = frappe.get_doc({
            "doctype": "Territory",
            "territory_name": territory,
            "parent_territory": root_territory,
            "is_group": 0,
        })
        terr.insert(ignore_permissions=True)

    # 创建新客户
    customer = frappe.get_doc({
        "doctype": "Customer",
        "customer_name": customer_name,
        "customer_group": customer_group,
        "territory": territory,
        "customer_type": "Company",
    })
    customer.insert(ignore_permissions=True)
    return f"已创建: {customer_name}"


def _create_price_list():
    """创建标准销售价格表

    Returns:
        str: 价格表名称
    """
    price_list_name = "标准销售价格表"

    # 检查价格表是否已存在
    if frappe.db.exists("Price List", price_list_name):
        return f"已存在: {price_list_name}"

    # 创建新价格表
    price_list = frappe.get_doc({
        "doctype": "Price List",
        "price_list_name": price_list_name,
        "enabled": 1,
        "selling": 1,
        "currency": "CNY",
    })
    price_list.insert(ignore_permissions=True)
    return f"已创建: {price_list_name}"


def _create_item():
    """创建测试商品：矿泉水

    Returns:
        str: 商品名称
    """
    item_code = "KS-001"
    item_name = "矿泉水"

    # 检查商品是否已存在
    if frappe.db.exists("Item", item_code):
        return f"已存在: {item_name} ({item_code})"

    # 先创建UOM"件"（如果不存在）
    _create_uom("件")

    # 动态获取商品组（必须是非Group类型）
    root_item_group = (
        frappe.db.get_value("Item Group", {"is_group": 1}, "name")
        or frappe.db.get_value("Item Group", {}, "name")
    )
    # 如果没有根商品组，创建一个
    if not root_item_group:
        ig = frappe.get_doc({
            "doctype": "Item Group",
            "item_group_name": "所有商品组",
            "is_group": 1,
        })
        ig.insert(ignore_permissions=True)
        root_item_group = ig.name

    # 创建非Group的子商品组
    item_group = "饮料"
    if not frappe.db.exists("Item Group", item_group):
        ig = frappe.get_doc({
            "doctype": "Item Group",
            "item_group_name": item_group,
            "parent_item_group": root_item_group,
            "is_group": 0,
        })
        ig.insert(ignore_permissions=True)

    # 创建新商品
    item = frappe.get_doc({
        "doctype": "Item",
        "item_code": item_code,
        "item_name": item_name,
        "item_group": item_group,
        "stock_uom": "件",
        "is_stock_item": 1,
        "is_sales_item": 1,
        "is_purchase_item": 1,
        "standard_rate": 2.0,
    })
    item.insert(ignore_permissions=True)

    # 单独创建Item Price记录（ERPNext中价格通过Item Price DocType存储）
    if frappe.db.exists("Price List", "标准销售价格表"):
        _create_item_price(item_code, "标准销售价格表", 2.0)

    return f"已创建: {item_name} ({item_code})"


def _create_uom(uom_name):
    """创建计量单位（如果不存在）

    Args:
        uom_name: UOM名称
    """
    if not frappe.db.exists("UOM", uom_name):
        uom = frappe.get_doc({
            "doctype": "UOM",
            "uom_name": uom_name,
            "must_be_whole_number": 0,
        })
        uom.insert(ignore_permissions=True)


def _create_item_price(item_code, price_list, rate):
    """创建商品价格记录

    Args:
        item_code: 商品编码
        price_list: 价格表名称
        rate: 单价
    """
    # 检查价格记录是否已存在
    existing = frappe.db.exists("Item Price", {
        "item_code": item_code,
        "price_list": price_list,
    })
    if existing:
        return

    # 创建新价格记录
    item_price = frappe.get_doc({
        "doctype": "Item Price",
        "item_code": item_code,
        "price_list": price_list,
        "price_list_rate": rate,
        "currency": "CNY",
        "uom": "件",
    })
    item_price.insert(ignore_permissions=True)


def _create_warehouse():
    """创建主仓库

    Returns:
        str: 仓库名称
    """
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        return "错误: 未配置默认公司"

    warehouse_name = "主仓库"
    abbr = "TC"
    full_name = f"{warehouse_name} - {abbr}"

    # 检查仓库是否已存在
    if frappe.db.exists("Warehouse", full_name):
        return f"已存在: {full_name}"

    # 创建新仓库
    warehouse = frappe.get_doc({
        "doctype": "Warehouse",
        "warehouse_name": warehouse_name,
        "company": company,
        "is_group": 0,
    })
    warehouse.insert(ignore_permissions=True)
    return f"已创建: {warehouse.warehouse_name}"


def _create_stock():
    """为矿泉水创建库存（通过库存盘点）

    Returns:
        str: 库存创建结果
    """
    item_code = "KS-001"

    # 检查商品是否存在
    if not frappe.db.exists("Item", item_code):
        return "错误: 商品矿泉水不存在"

    # 获取默认公司和仓库
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    if not company:
        return "错误: 未配置默认公司"

    # 查找可用的仓库
    warehouse = frappe.db.get_value("Warehouse", {"company": company, "is_group": 0}, "name")
    if not warehouse:
        return "错误: 未找到可用仓库"

    # 检查当前库存
    current_qty = frappe.db.get_value(
        "Bin",
        {"item_code": item_code, "warehouse": warehouse},
        "actual_qty",
    ) or 0

    # 如果已有库存，跳过
    if current_qty > 0:
        return f"已有库存: {current_qty} 件"

    # 查找Asset类型的会计科目（用于库存盘点）
    expense_account = frappe.db.get_value(
        "Account",
        {"company": company, "root_type": "Asset", "account_type": "Stock"},
        "name",
    )
    if not expense_account:
        # 退而求其次，查找任何Asset类型科目
        expense_account = frappe.db.get_value(
            "Account",
            {"company": company, "root_type": "Asset", "is_group": 0},
            "name",
        )

    # 通过库存盘点创建初始库存
    stock_reconciliation = frappe.get_doc({
        "doctype": "Stock Reconciliation",
        "purpose": "Stock Reconciliation",
        "company": company,
        "expense_account": expense_account,
        "items": [{
            "item_code": item_code,
            "warehouse": warehouse,
            "qty": 1000,
            "valuation_rate": 1.5,
        }],
    })
    stock_reconciliation.insert(ignore_permissions=True)
    stock_reconciliation.submit()

    return f"已创建库存: 1000件 (仓库: {warehouse})"


@frappe.whitelist(allow_guest=True)
def check_test_data():
    """检查测试数据是否存在

    Returns:
        dict: 测试数据状态
    """
    return {
        "customer_exists": frappe.db.exists("Customer", "张三超市"),
        "item_exists": frappe.db.exists("Item", "KS-001"),
        "price_list_exists": frappe.db.exists("Price List", "标准销售价格表"),
        "warehouse_count": frappe.db.count("Warehouse", {"is_group": 0}),
        "item_stock": _get_item_stock_info(),
        "customer_groups": frappe.get_all("Customer Group", fields=["name"]),
        "territories": frappe.get_all("Territory", fields=["name"]),
        "item_groups": frappe.get_all("Item Group", fields=["name"]),
        "companies": frappe.get_all("Company", fields=["name", "abbr"]),
        "default_company": frappe.db.get_single_value("Global Defaults", "default_company"),
        "llm_config": _get_llm_config_status(),
    }


def _get_llm_config_status():
    """获取LLM配置状态

    Returns:
        dict: LLM配置信息（隐藏API Key）
    """
    return {
        "llm_api_url": frappe.db.get_single_value("AI ERP Settings", "llm_api_url") or "未配置",
        "llm_model": frappe.db.get_single_value("AI ERP Settings", "llm_model") or "未配置",
        "llm_api_key_configured": bool(frappe.db.get_single_value("AI ERP Settings", "llm_api_key")),
        "temperature": frappe.db.get_single_value("AI ERP Settings", "temperature") or 0.7,
    }


@frappe.whitelist(allow_guest=True)
def setup_deepseek():
    """配置DeepSeek LLM（预设参数，方便测试）

    Returns:
        str: 配置结果
    """
    # 配置DeepSeek LLM
    frappe.db.set_single_value("AI ERP Settings", "llm_api_url", "https://api.deepseek.com/v1")
    frappe.db.set_single_value("AI ERP Settings", "llm_api_key", "sk-53324706c34e4ab88a4417a2d5465e3a")
    frappe.db.set_single_value("AI ERP Settings", "llm_model", "deepseek-v4-flash")
    frappe.db.set_single_value("AI ERP Settings", "temperature", 0.7)

    frappe.db.commit()

    # 验证配置
    from ai_erp.ai.llm_service import get_llm_config
    config = get_llm_config()

    return f"DeepSeek配置完成: {config['api_url']} / {config['model']} / API Key已设置: {bool(config['api_key'])}"


@frappe.whitelist(allow_guest=True)
def test_llm_connection():
    """测试LLM API连通性

    Returns:
        dict: 测试结果
    """
    from ai_erp.ai.llm_service import call_llm, get_llm_config

    result = {
        "config": {},
        "success": False,
        "response": None,
        "error": None,
    }

    try:
        config = get_llm_config()
        result["config"] = {
            "api_url": config["api_url"],
            "model": config["model"],
            "api_key_configured": bool(config["api_key"]),
        }

        # 发送测试请求
        response = call_llm(
            messages=[{"role": "user", "content": "你好，请用一句话介绍你自己"}],
            temperature=0.7,
        )
        result["success"] = True
        result["response"] = response["content"]
    except Exception as e:
        result["error"] = str(e)

    return result


@frappe.whitelist(allow_guest=True)
def configure_llm(api_url, api_key, model="gpt-4o-mini", temperature=0.7):
    """配置LLM API设置

    Args:
        api_url: LLM API地址（如 https://api.openai.com/v1）
        api_key: API Key
        model: 模型名称
        temperature: 温度参数

    Returns:
        str: 配置结果
    """
    # 更新AI ERP Settings
    frappe.db.set_single_value("AI ERP Settings", "llm_api_url", api_url)
    frappe.db.set_single_value("AI ERP Settings", "llm_api_key", api_key)
    frappe.db.set_single_value("AI ERP Settings", "llm_model", model)
    frappe.db.set_single_value("AI ERP Settings", "temperature", temperature)
    frappe.db.commit()

    return f"LLM配置已更新: {api_url} / {model}"


def _get_item_stock_info():
    """获取矿泉水的库存信息

    Returns:
        dict: 库存信息
    """
    if not frappe.db.exists("Item", "KS-001"):
        return {"exists": False}

    bins = frappe.get_all(
        "Bin",
        filters={"item_code": "KS-001"},
        fields=["warehouse", "actual_qty", "projected_qty"],
    )

    return {
        "exists": True,
        "bins": bins,
        "total_qty": sum(b["actual_qty"] for b in bins),
    }
