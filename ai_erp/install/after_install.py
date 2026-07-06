"""ai_erp应用安装后初始化"""

import frappe


def after_install():
    """应用安装后执行的初始化操作"""
    # 创建AI ERP Settings默认配置
    if not frappe.db.exists("AI ERP Settings", "AI ERP Settings"):
        settings = frappe.get_doc({
            "doctype": "AI ERP Settings",
            "llm_api_url": "https://api.openai.com/v1",
            "llm_model": "gpt-4o-mini",
            "temperature": 0.7,
        })
        settings.insert(ignore_permissions=True)
    
    # 清除缓存
    frappe.clear_cache()
