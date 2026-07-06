# -*- coding: utf-8 -*-
# Copyright (c) 2026, AI ERP Team and contributors
# For license information, please see license.txt

"""AI Tool Execution Log - 工具执行日志DocType

详细记录每一次工具调用的完整信息，包括：
- 调用参数与返回结果
- 执行成功/失败状态
- 执行耗时
- 错误分类

该日志是3天周期自动优化机制的核心数据源，
用于分析工具成功率、定位高频错误、优化提示词。
"""

from __future__ import unicode_literals
import frappe
from frappe.model.document import Document


class AIToolExecutionLog(Document):
    """工具执行日志文档

    被stream_chat.py在每次工具执行后写入，
    被optimization_analyzer.py在3天周期分析时读取。
    """
    pass
