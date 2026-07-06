# -*- coding: utf-8 -*-
# Copyright (c) 2026, AI ERP Team and contributors
# For license information, please see license.txt

"""AI Optimization Record - 优化记录DocType

每3天自动生成的分析报告，包含：
- 周期内的交互/工具/错误统计摘要
- 按错误类别、工具维度的明细聚合
- 自动生成的优化建议（供人工审核或自动应用）

由optimization_analyzer.py在cron触发时创建，
可在Frappe后台List查看历史报告。
"""

from __future__ import unicode_literals
from frappe.model.document import Document


class AIOptimizationRecord(Document):
    """优化记录文档

    生命周期：pending → analyzing → completed → applied
    - pending:    cron刚触发，尚未开始分析
    - analyzing:  正在聚合日志数据
    - completed:  分析完成，建议已生成
    - applied:    优化建议已被应用（标记resolved）
    - failed:     分析过程出错
    """
    pass
