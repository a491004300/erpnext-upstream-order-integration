import frappe
from frappe.model.document import Document


class AIConversation(Document):
    def before_insert(self):
        """插入前设置初始值"""
        if not self.conversation_id:
            self.conversation_id = frappe.generate_hash(length=20)
        if not self.started_at:
            self.started_at = frappe.utils.now()
        if not self.status:
            self.status = "Active"

    def before_save(self):
        """保存前更新消息计数"""
        if self.is_new():
            self.message_count = 0
