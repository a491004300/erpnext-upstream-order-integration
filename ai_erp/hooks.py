"""ai_erp应用钩子配置"""

app_name = "ai_erp"
app_title = "AI ERP"
app_publisher = "AI ERP Team"
app_description = "AI驱动的ERP SaaS服务扩展应用"
app_email = "aierp@example.com"
app_license = "MIT"

# 固定数据（安装时创建）
fixtures = []

# 安装后执行的钩子
after_install = "ai_erp.install.after_install.after_install"

# ========== 自动记账钩子（默认开启） ==========
# 业务规则：入库即记应付、出库即记应收，无需用户手动创建发票
# 钩子触发时机：单据提交（submit）后自动执行
# 容错策略：自动创建失败仅记录日志，不影响原单据提交
doc_events = {
    "Purchase Receipt": {
        "after_submit": "ai_erp.ai.auto_invoicing.on_purchase_receipt_submit"
    },
    "Delivery Note": {
        "after_submit": "ai_erp.ai.auto_invoicing.on_delivery_note_submit"
    }
}

# 定时任务（cron钩子）
# 每3天的凌晨2点执行AI自我优化分析，扫描日志生成优化建议
scheduler_events = {
    "cron": {
        # 分 时 日 月 周：每3天凌晨2点
        "0 2 */3 * *": [
            "ai_erp.ai.optimization_analyzer.run_periodic_analysis"
        ]
    }
}

# DocType导出时包含的固定数据
# fixed_data = []
