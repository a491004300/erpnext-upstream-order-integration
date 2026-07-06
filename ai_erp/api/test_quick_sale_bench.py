"""测试快速销售流程 - 在bench环境中运行"""

import frappe
import traceback


def test_quick_sale():
    """测试快速销售流程"""
    print("=" * 60)
    print("测试快速销售流程")
    print("=" * 60)
    
    try:
        # 1. 获取默认公司
        company = frappe.db.get_single_value("Global Defaults", "default_company")
        print(f"\n1. 默认公司: {company}")
        
        # 2. 检查客户
        print("\n2. 检查客户...")
        customers = frappe.get_all("Customer", filters={"customer_name": ["like", "%零售%"]}, limit=5)
        print(f"   找到 {len(customers)} 个名称包含'零售'的客户")
        for c in customers:
            print(f"     - {c.name}")
        
        test_customer = None
        if customers:
            test_customer = customers[0].name
        else:
            # 找一个已有的客户来测试
            all_customers = frappe.get_all("Customer", limit=1)
            if all_customers:
                test_customer = all_customers[0].name
                print(f"   使用已有客户: {test_customer}")
            else:
                print("   创建测试客户'散客'...")
                from ai_erp.tools.customer_management_tools import create_customer
                result = create_customer(customer_name="散客")
                test_customer = result.get("docname")
                print(f"   创建成功: {test_customer}")
        
        # 3. 检查商品
        print("\n3. 检查商品...")
        items = frappe.get_all("Item", filters={"item_name": ["like", "%矿泉水%"], "disabled": 0}, limit=5)
        print(f"   找到 {len(items)} 个名称包含'矿泉水'的商品")
        for item in items:
            print(f"     - {item.name}")
        
        test_item = None
        if items:
            test_item = items[0].name
        else:
            print("   创建测试商品'矿泉水'...")
            from ai_erp.tools.item_management_tools import create_item
            result = create_item(
                item_code="MINERAL_WATER",
                item_name="矿泉水",
                item_group="消费品",
                standard_rate=3.0,
                is_stock_item=1,
            )
            test_item = result.get("docname")
            print(f"   创建成功: {test_item}")
        
        # 4. 检查现金账户
        print("\n4. 检查现金账户...")
        from ai_erp.tools.sales_process_tools import _get_default_cash_account
        cash_account = _get_default_cash_account(company)
        print(f"   默认现金账户: {cash_account}")
        
        # 5. 检查仓库
        print("\n5. 检查仓库...")
        default_warehouse = frappe.db.get_single_value("Stock Settings", "default_warehouse")
        print(f"   默认仓库: {default_warehouse}")
        
        if not default_warehouse:
            warehouses = frappe.get_all("Warehouse", filters={"company": company}, limit=1)
            if warehouses:
                default_warehouse = warehouses[0].name
                print(f"   使用仓库: {default_warehouse}")
        
        # 6. 测试创建收款凭证
        print("\n" + "=" * 60)
        print("6. 测试创建收款凭证")
        print("=" * 60)
        try:
            from ai_erp.tools.sales_process_tools import create_payment_entry
            result = create_payment_entry(
                payment_type="Receive",
                party_type="Customer",
                party=test_customer,
                paid_amount=100.0,
            )
            print(f"   ✅ 创建收款凭证成功: {result.get('docname')}")
            print(f"      金额: {result.get('paid_amount')}")
            print(f"      状态: {result.get('status')}")
        except Exception as e:
            print(f"   ❌ 创建收款凭证失败: {e}")
            traceback.print_exc()
        
        # 7. 测试创建销售发票
        print("\n" + "=" * 60)
        print("7. 测试创建销售发票")
        print("=" * 60)
        try:
            from ai_erp.tools.sales_process_tools import create_sales_invoice
            result = create_sales_invoice(
                customer=test_customer,
                items=[
                    {"item_code": test_item, "qty": 2, "rate": 3.0}
                ],
            )
            print(f"   ✅ 创建销售发票成功: {result.get('docname')}")
            print(f"      总金额: {result.get('grand_total')}")
            print(f"      状态: {result.get('status')}")
        except Exception as e:
            print(f"   ❌ 创建销售发票失败: {e}")
            traceback.print_exc()
        
        # 8. 测试快速销售
        print("\n" + "=" * 60)
        print("8. 测试快速销售 (quick_sale)")
        print("=" * 60)
        try:
            from ai_erp.tools.sales_process_tools import quick_sale
            result = quick_sale(
                customer=test_customer,
                items=[
                    {"item_code": test_item, "qty": 3, "rate": 3.0}
                ],
            )
            print(f"   ✅ 快速销售成功!")
            print(f"      销售订单: {result.get('sales_order', {}).get('docname')}")
            print(f"      销售发票: {result.get('sales_invoice', {}).get('docname')}")
            print(f"      收款凭证: {result.get('payment_entry', {}).get('docname')}")
            print(f"      总金额: {result.get('summary', {}).get('total_amount')}")
            
            # 验证发票状态
            si_name = result.get('sales_invoice', {}).get('docname')
            if si_name:
                si = frappe.get_doc("Sales Invoice", si_name)
                print(f"      发票状态: {si.status}")
                print(f"      未结金额: {si.outstanding_amount}")
            
            return {"success": True, "result": result}
            
        except Exception as e:
            print(f"   ❌ 快速销售失败: {e}")
            traceback.print_exc()
            return {"success": False, "error": str(e)}
        
    except Exception as e:
        print(f"\n测试失败: {e}")
        traceback.print_exc()
        return {"success": False, "error": str(e)}
