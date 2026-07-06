#!/usr/bin/env python3
"""检查AI ERP Settings服务开关状态"""
import frappe


@frappe.whitelist(allow_guest=True)
def check():
    """检查所有服务开关和工具注册状态"""
    result = {}

    # 检查所有服务开关
    fields = [
        "enable_customer_service", "enable_supplier_service",
        "enable_item_service", "enable_stock_service",
        "enable_warehouse_service", "enable_sales_service",
        "enable_purchase_service", "enable_accounting_service",
        "enable_expense_service",
    ]

    result["service_switches"] = {}
    for field in fields:
        try:
            value = frappe.db.get_single_value("AI ERP Settings", field)
            result["service_switches"][field] = str(value)
        except Exception as e:
            result["service_switches"][field] = f"ERROR: {e}"

    # 检查LLM配置
    result["llm_config"] = {}
    for field in ["llm_api_url", "llm_model", "max_tool_calls"]:
        try:
            value = frappe.db.get_single_value("AI ERP Settings", field)
            result["llm_config"][field] = str(value)
        except Exception as e:
            result["llm_config"][field] = f"ERROR: {e}"

    # 检查工具注册
    from ai_erp.ai import tool_registry
    from ai_erp.tools import item_tools, customer_tools, stock_tools, sales_order_tools
    from ai_erp.tools import purchase_order_tools, stock_entry_tools, accounting_tools
    from ai_erp.tools import customer_management_tools, supplier_tools, bank_account_tools
    from ai_erp.tools import account_management_tools, expense_tools, item_management_tools
    from ai_erp.tools import warehouse_tools, sales_process_tools

    all_tools = tool_registry.get_all_tools()
    result["total_tools"] = len(all_tools)

    # 检查启用的服务
    from ai_erp.ai.prompt_templates import is_tool_enabled, get_enabled_services
    result["enabled_services"] = get_enabled_services()
    result["enabled_tools_count"] = len([t for t in all_tools if is_tool_enabled(t["name"])])

    return result
