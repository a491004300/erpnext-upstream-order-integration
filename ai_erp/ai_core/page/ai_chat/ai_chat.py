"""AI ERP 聊天助手页面"""

import frappe


def get_context(context):
    """获取页面上下文"""
    context.title = "AI ERP 助手"
    context.no_cache = 1
    context.csrf_token = frappe.session.csrf_token
    return context