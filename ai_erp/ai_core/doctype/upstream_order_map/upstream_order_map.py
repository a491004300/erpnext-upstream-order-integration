"""Upstream Order Map - 上游订单映射"""

import frappe
from frappe.model.document import Document


class UpstreamOrderMap(Document):
    """上游订单与本地采购订单的映射关系，用于幂等性检查"""
    
    pass
