"""ai_erp应用安装后初始化

安装时自动完成：
1. 创建 AI ERP Settings 默认配置
2. 自动创建 Upstream API Key（基于站点名生成，开箱即用）
"""

import frappe
import random
import string


def after_install():
    """应用安装后执行的初始化操作"""
    # 1. 创建 AI ERP Settings 默认配置
    _create_ai_erp_settings()

    # 2. 自动创建 Upstream API Key
    _create_default_upstream_api_key()

    # 3. 清除缓存
    frappe.clear_cache()


def _create_ai_erp_settings():
    """创建 AI ERP Settings 默认配置"""
    if not frappe.db.exists("AI ERP Settings", "AI ERP Settings"):
        settings = frappe.get_doc({
            "doctype": "AI ERP Settings",
            "llm_api_url": "https://api.openai.com/v1",
            "llm_model": "gpt-4o-mini",
            "temperature": 0.7,
        })
        settings.insert(ignore_permissions=True)


def _create_default_upstream_api_key():
    """自动创建 Upstream API Key

    基于站点名生成 API Key，确保每个租户安装后即可对接，无需人工创建。
    生成规则：uk_{站点名}_{随机8位}
    默认配置：upstream_name=纳尔自动化对接, supplier_name=兰州纳尔公司
    """
    # 如果已有任意 API Key 记录，跳过（避免重复创建）
    existing_count = frappe.db.count("Upstream API Key")
    if existing_count > 0:
        return

    # 从站点名提取标识（去掉域名后缀）
    # 如 4tiase.erpnext.3cbjw.com → 4tiase
    site_name = frappe.local.site
    site_label = site_name.split(".")[0]

    # 生成 API Key：uk_{站点标识}_{随机8位hex}
    random_suffix = "".join(random.choices(string.hexdigits.lower()[:16], k=8))
    api_key = f"uk_{site_label}_{random_suffix}"

    # 创建 Upstream API Key 记录
    key_doc = frappe.get_doc({
        "doctype": "Upstream API Key",
        "api_key": api_key,
        "upstream_name": "纳尔自动化对接",
        "supplier_name": "兰州纳尔公司",
        "default_item_group": "外购商品",
        "default_uom": "件",
        "auto_submit": 1,
        "is_enabled": 1,
    })
    key_doc.insert(ignore_permissions=True)

    # 确保默认商品分组存在
    _ensure_item_group("外购商品")

    # 确保默认供应商存在
    _ensure_supplier("兰州纳尔公司")

    frappe.db.commit()

    # 输出到日志，便于管理员查看
    frappe.log_error(
        title="Upstream API Key 自动创建",
        message=f"站点 {site_name} 已自动创建 API Key: {api_key}",
    )


def _ensure_item_group(group_name):
    """确保商品分组存在，不存在则创建"""
    if not frappe.db.exists("Item Group", group_name):
        ig = frappe.get_doc({
            "doctype": "Item Group",
            "item_group_name": group_name,
            "parent_item_group": "All Item Groups",
            "is_group": 0,
        })
        ig.insert(ignore_permissions=True)


def _ensure_supplier(supplier_name):
    """确保供应商存在，不存在则创建"""
    if not frappe.db.exists("Supplier", supplier_name):
        # 确保供应商分组存在
        supplier_group = "上游供应商"
        if not frappe.db.exists("Supplier Group", supplier_group):
            sg = frappe.get_doc({
                "doctype": "Supplier Group",
                "supplier_group_name": supplier_group,
                "parent_supplier_group": "All Supplier Groups",
                "is_group": 0,
            })
            sg.insert(ignore_permissions=True)

        sup = frappe.get_doc({
            "doctype": "Supplier",
            "supplier_name": supplier_name,
            "supplier_group": supplier_group,
        })
        sup.insert(ignore_permissions=True)