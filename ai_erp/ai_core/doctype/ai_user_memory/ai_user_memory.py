# -*- coding: utf-8 -*-
# Copyright (c) 2026, AI ERP Team and contributors
# For license information, please see license.txt

"""AI User Memory - 账号级长上下文记忆DocType

为每个用户账号维护一份持久化记忆文件，包含：
- 用户性格特征与沟通风格偏好
- 业务背景与常处理任务
- 历史交互的累积摘要

在每次对话开始时，memory_text字段会被注入到system prompt中，
让大模型"记住"用户的历史和偏好，实现跨对话的个性化服务。

由于使用1M上下文模型，记忆会尽可能详细，仅在上下文满时才压缩。
"""

from __future__ import unicode_literals
import frappe
from frappe.model.document import Document


class AIUserMemory(Document):
    """用户记忆文档

    生命周期：
    - 首次对话时自动创建（每用户一条，按user字段唯一命名）
    - 每次对话结束（或每N轮）后更新统计数据和interaction_summary
    - memory_text由rebuild_memory_text自动生成

    被context_manager.get_user_memory_context()读取，注入到LLM上下文。
    """
    pass
