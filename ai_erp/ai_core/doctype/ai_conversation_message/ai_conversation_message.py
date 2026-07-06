import frappe
from frappe.model.document import Document


class AIConversationMessage(Document):
    def before_insert(self):
        """插入前设置初始值"""
        if not self.message_id:
            self.message_id = frappe.generate_hash(length=20)
        if not self.created_at:
            self.created_at = frappe.utils.now()
