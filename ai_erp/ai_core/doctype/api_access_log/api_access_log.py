"""API Access Log - API访问日志"""

import frappe
from frappe.model.document import Document


class APIAccessLog(Document):
    """API访问日志，记录所有上游系统的API调用情况"""
    
    pass
