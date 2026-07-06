"""测试快速销售流程 - 直接测试工具函数

使用方法：
    bench --site your_site execute ai_erp.api.test_quick_sale.test_quick_sale_flow
"""

import frappe


def test_quick_sale_flow():
    """测试完整的快速销售流程
    
    流程：检查客户 -> 检查商品 -> 创建销售订单 -> 创建销售发票 -> 创建收款凭证
    """
    print("=" * 60)
    print("开始测试快速销售流程")
    print("=" * 60)
    
    # 获取默认公司
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    print(f"\n1. 默认公司: {company}")
    
    # 检查测试数据是否存在
    print("\n2. 检查测试数据...")
    
    # 2.1 检查客户"零售客户"
    customers = frappe.get_all("Customer", filters={"customer_name": ["like", "%零售%"]}, limit=5)
    print(f"   找到 {len(customers)} 个名称包含'零售'的客户:")
    for c in customers:
        print(f"     - {c.name}")
    
    # 2.2 检查商品"矿泉水"
    items = frappe.get_all("Item", filters={"item_name": ["like", "%矿泉水%"], "disabled": 0}, limit=5)
    print(f"   找到 {len(items)} 个名称包含'矿泉水'的商品:")
    for item in items:
        print(f"     - {item.name}")
    
    # 2.3 检查现金账户
    cash_accounts = frappe.get_all(
        "Account",
        filters={"company": company, "account_type": "Cash", "is_group": 0, "disabled": 0},
        fields=["name", "account_name", "account_type"],
    )
    print(f"   找到 {len(cash_accounts)} 个现金账户:")
    for acc in cash_accounts:
        print(f"     - {acc.name} ({acc.account_type})")
    
    # 2.4 检查默认仓库
    default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
    print(f"   默认仓库: {default_warehouse}")
    
    # 3. 测试创建客户（如果不存在）
    print("\n3. 准备测试数据...")
    test_customer = None
    if customers:
        test_customer = customers[0].name
        print(f"   使用已有客户: {test_customer}")
    else:
        print("   没有找到零售客户，创建测试客户...")
        try:
            from ai_erp.tools.customer_management_tools import create_customer
            result = create_customer(customer_name="零售客户")
            test_customer = result.get("docname")
            print(f"   创建客户成功: {test_customer}")
        except Exception as e:
            print(f"   创建客户失败: {e}")
            return {"error": f"创建客户失败: {e}"}
    
    # 4. 测试商品
    test_item = None
    if items:
        test_item = items[0].name
        print(f"   使用已有商品: {test_item}")
    else:
        print("   没有找到矿泉水商品，创建测试商品...")
        try:
            from ai_erp.tools.item_management_tools import create_item
            result = create_item(
                item_code="MINERAL_WATER",
                item_name="矿泉水",
                item_group="消费品",
                standard_rate=3.0,
                is_stock_item=1,
            )
            test_item = result.get("docname")
            print(f"   创建商品成功: {test_item}")
        except Exception as e:
            print(f"   创建商品失败: {e}")
            return {"error": f"创建商品失败: {e}"}
    
    # 5. 获取商品信息（包含价格）
    item_doc = frappe.get_doc("Item", test_item)
    print(f"\n4. 商品信息:")
    print(f"   编码: {item_doc.item_code}")
    print(f"   名称: {item_doc.item_name}")
    print(f"   标准售价: {item_doc.standard_rate}")
    
    # 6. 测试快速销售
    print("\n" + "=" * 60)
    print("5. 测试快速销售 (quick_sale)")
    print("=" * 60)
    
    try:
        from ai_erp.tools.sales_process_tools import quick_sale
        
        result = quick_sale(
            customer=test_customer,
            items=[
                {
                    "item_code": test_item,
                    "qty": 3,
                    "rate": 3.0,
                }
            ],
            payment_account=cash_accounts[0].name if cash_accounts else None,
        )
        
        print(f"\n   快速销售成功!")
        print(f"   销售订单: {result.get('sales_order', {}).get('docname')}")
        print(f"   销售发票: {result.get('sales_invoice', {}).get('docname')}")
        print(f"   收款凭证: {result.get('payment_entry', {}).get('docname')}")
        print(f"   总金额: {result.get('summary', {}).get('total_amount')}")
        
        # 验证发票状态
        si_name = result.get("sales_invoice", {}).get("docname")
        if si_name:
            si = frappe.get_doc("Sales Invoice", si_name)
            print(f"\n   发票状态: {si.status}")
            print(f"   未结金额: {si.outstanding_amount}")
        
        # 验证收款凭证状态
        pe_name = result.get("payment_entry", {}).get("docname")
        if pe_name:
            pe = frappe.get_doc("Payment Entry", pe_name)
            print(f"   收款凭证状态: {pe.status}")
            print(f"   收款金额: {pe.paid_amount}")
        
        return {
            "success": True,
            "result": result,
        }
        
    except Exception as e:
        print(f"\n   快速销售失败: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e),
        }


def test_create_payment_entry():
    """测试创建收款凭证"""
    print("=" * 60)
    print("测试创建收款凭证 (create_payment_entry)")
    print("=" * 60)
    
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    
    # 获取一个客户
    customers = frappe.get_all("Customer", limit=1)
    if not customers:
        print("没有客户数据")
        return
    customer = customers[0].name
    
    try:
        from ai_erp.tools.sales_process_tools import create_payment_entry
        
        result = create_payment_entry(
            payment_type="Receive",
            party_type="Customer",
            party=customer,
            paid_amount=100.0,
        )
        
        print(f"\n创建收款凭证成功!")
        print(f"凭证名称: {result.get('docname')}")
        print(f"收款金额: {result.get('paid_amount')}")
        print(f"状态: {result.get('status')}")
        
        return result
    except Exception as e:
        print(f"创建收款凭证失败: {e}")
        import traceback
        traceback.print_exc()
        return None


def test_create_sales_invoice():
    """测试创建销售发票"""
    print("=" * 60)
    print("测试创建销售发票 (create_sales_invoice)")
    print("=" * 60)
    
    company = frappe.db.get_single_value("Global Defaults", "default_company")
    
    # 获取一个客户
    customers = frappe.get_all("Customer", limit=1)
    if not customers:
        print("没有客户数据")
        return
    customer = customers[0].name
    
    # 获取一个商品
    items = frappe.get_all("Item", filters={"is_stock_item": 1, "disabled": 0}, limit=1)
    if not items:
        print("没有商品数据")
        return
    item_code = items[0].name
    
    try:
        from ai_erp.tools.sales_process_tools import create_sales_invoice
        
        result = create_sales_invoice(
            customer=customer,
            items=[
                {"item_code": item_code, "qty": 2, "rate": 10.0}
            ],
        )
        
        print(f"\n创建销售发票成功!")
        print(f"发票名称: {result.get('docname')}")
        print(f"总金额: {result.get('grand_total')}")
        print(f"状态: {result.get('status')}")
        
        return result
    except Exception as e:
        print(f"创建销售发票失败: {e}")
        import traceback
        traceback.print_exc()
        return None
