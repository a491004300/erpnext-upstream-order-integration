"""Upstream API Key - 上游系统API密钥管理"""

import frappe
from frappe.model.document import Document


class UpstreamAPIKey(Document):
    """上游系统API密钥，用于验证下游/上游系统的对接权限"""
    
    pass
