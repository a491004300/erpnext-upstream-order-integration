# -*- coding: utf-8 -*-
"""AI自我优化分析器 - 3天周期自动扫描分析

每3天自动扫描周期内的所有日志（交互日志、工具执行日志、错误日志），
生成统计分析报告和优化建议，创建 AI Optimization Record 记录。

分析维度：
1. 交互统计：总交互数、用户分布、活跃时段
2. 工具性能：各工具调用次数、成功率、平均耗时
3. 错误分析：按错误类别聚合、高频错误定位、严重级别分布
4. 优化建议：基于统计自动生成改进方向

触发方式：Frappe cron 钩子（hooks.py scheduler_events）
"""

import json
import frappe
from frappe.utils import add_to_date, now_datetime, get_datetime


def run_periodic_analysis():
    """3天周期分析入口函数（由cron钩子调用）

    执行流程：
    1. 确定分析周期（最近3天）
    2. 创建 Optimization Record（status=analyzing）
    3. 聚合各类日志数据
    4. 生成优化建议
    5. 更新 Record（status=completed）
    6. 标记已分析的日志为 resolved=1

    异常处理：任何步骤出错都将 Record 标记为 status=failed
    """
    period_end = now_datetime()
    period_start = add_to_date(period_end, days=-3)

    # 创建分析记录
    record = frappe.get_doc({
        "doctype": "AI Optimization Record",
        "record_id": frappe.generate_hash(),
        "analysis_period_start": period_start,
        "analysis_period_end": period_end,
        "status": "analyzing",
        "generated_at": now_datetime(),
    })
    record.insert(ignore_permissions=True)

    try:
        # 1. 聚合统计数据
        stats = _gather_statistics(period_start, period_end)

        # 2. 填充统计字段到记录
        record.total_interactions = stats["total_interactions"]
        record.total_tool_calls = stats["total_tool_calls"]
        record.tool_success_rate = stats["tool_success_rate"]
        record.total_errors = stats["total_errors"]
        record.critical_errors = stats["critical_errors"]
        record.error_breakdown = json.dumps(stats["error_breakdown"], ensure_ascii=False)
        record.tool_performance = json.dumps(stats["tool_performance"], ensure_ascii=False)

        # 3. 生成优化建议
        suggestions = _generate_suggestions(stats)
        record.optimization_suggestions = suggestions

        # 4. 标记为完成
        record.status = "completed"
        record.save(ignore_permissions=True)

        # 5. 标记周期内的日志为已分析（resolved=1）
        _mark_logs_resolved(period_start, period_end)

        frappe.logger().info(
            "AI优化分析完成: 周期 {} ~ {}, 交互{}次, 工具调用{}次, 错误{}个".format(
                period_start, period_end,
                stats["total_interactions"], stats["total_tool_calls"], stats["total_errors"]
            )
        )
        return record.name

    except Exception as e:
        # 分析失败，标记记录并记录错误
        record.status = "failed"
        record.optimization_suggestions = f"分析过程出错: {str(e)}"
        record.save(ignore_permissions=True)
        frappe.logger().error("AI优化分析失败: {}".format(str(e)))
        return record.name


def _gather_statistics(period_start, period_end):
    """聚合周期内所有日志的统计数据

    Args:
        period_start: 周期开始时间
        period_end: 周期结束时间

    Returns:
        dict: 统计数据字典
    """
    # 1. 交互统计
    total_interactions = frappe.db.count("AI Interaction Log", {
        "timestamp": ["between", [period_start, period_end]],
    })

    # 2. 工具执行统计
    tool_logs = frappe.get_all(
        "AI Tool Execution Log",
        filters={"timestamp": ["between", [period_start, period_end]]},
        fields=["tool_name", "success", "duration_ms", "error_category"],
    )
    total_tool_calls = len(tool_logs)
    successful_calls = sum(1 for t in tool_logs if t.get("success"))
    tool_success_rate = round((successful_calls / total_tool_calls * 100), 2) if total_tool_calls > 0 else 0

    # 3. 错误统计
    error_logs = frappe.get_all(
        "AI Error Log",
        filters={"timestamp": ["between", [period_start, period_end]]},
        fields=["error_category", "severity", "tool_name"],
    )
    total_errors = len(error_logs)
    critical_errors = sum(1 for e in error_logs if e.get("severity") == "critical")

    # 4. 按错误类别聚合
    error_breakdown = {}
    for e in error_logs:
        cat = e.get("error_category") or "other"
        error_breakdown[cat] = error_breakdown.get(cat, 0) + 1

    # 5. 按工具聚合性能数据
    tool_performance = {}
    for t in tool_logs:
        name = t.get("tool_name") or "unknown"
        if name not in tool_performance:
            tool_performance[name] = {"calls": 0, "success": 0, "total_duration_ms": 0}
        tool_performance[name]["calls"] += 1
        if t.get("success"):
            tool_performance[name]["success"] += 1
        tool_performance[name]["total_duration_ms"] += t.get("duration_ms") or 0

    # 计算每个工具的成功率和平均耗时
    for name, perf in tool_performance.items():
        perf["success_rate"] = round(perf["success"] / perf["calls"] * 100, 2) if perf["calls"] > 0 else 0
        perf["avg_duration_ms"] = round(perf["total_duration_ms"] / perf["calls"], 2) if perf["calls"] > 0 else 0
        del perf["total_duration_ms"]

    # 6. 错误中的工具分布
    error_tool_breakdown = {}
    for e in error_logs:
        if e.get("tool_name"):
            error_tool_breakdown[e["tool_name"]] = error_tool_breakdown.get(e["tool_name"], 0) + 1

    return {
        "total_interactions": total_interactions,
        "total_tool_calls": total_tool_calls,
        "tool_success_rate": tool_success_rate,
        "total_errors": total_errors,
        "critical_errors": critical_errors,
        "error_breakdown": error_breakdown,
        "tool_performance": tool_performance,
        "error_tool_breakdown": error_tool_breakdown,
    }


def _generate_suggestions(stats):
    """基于统计数据自动生成优化建议

    分析策略：
    - 成功率低于80%的工具 → 建议排查
    - 高频错误类别 → 建议优先修复
    - critical错误 → 建议立即处理
    - 耗时过长的工具 → 建议优化性能

    Args:
        stats: 统计数据字典

    Returns:
        str: Markdown格式的优化建议
    """
    suggestions = ["# AI系统优化建议报告\n"]
    suggestions.append(f"**分析周期统计**：交互{stats['total_interactions']}次，"
                       f"工具调用{stats['total_tool_calls']}次，"
                       f"成功率{stats['tool_success_rate']}%，"
                       f"错误{stats['total_errors']}个（其中严重{stats['critical_errors']}个）\n")

    # 1. 严重错误告警
    if stats["critical_errors"] > 0:
        suggestions.append("## ⚠️ 严重错误告警")
        suggestions.append(f"本周期出现 **{stats['critical_errors']}** 个严重错误，建议立即排查系统可用性问题。\n")

    # 2. 高频错误类别分析
    if stats["error_breakdown"]:
        suggestions.append("## 错误类别分布")
        sorted_errors = sorted(stats["error_breakdown"].items(), key=lambda x: x[1], reverse=True)
        for cat, count in sorted_errors[:5]:
            suggestion_text = _get_error_suggestion(cat, count)
            suggestions.append(f"- **{cat}**: {count}次 — {suggestion_text}")
        suggestions.append("")

    # 3. 工具性能分析
    if stats["tool_performance"]:
        suggestions.append("## 工具性能分析")
        # 按调用次数排序
        sorted_tools = sorted(stats["tool_performance"].items(),
                              key=lambda x: x[1]["calls"], reverse=True)
        for name, perf in sorted_tools:
            status_icon = "✅" if perf["success_rate"] >= 90 else ("⚠️" if perf["success_rate"] >= 70 else "❌")
            suggestions.append(
                f"- {status_icon} **{name}**: 调用{perf['calls']}次，"
                f"成功率{perf['success_rate']}%，平均耗时{perf['avg_duration_ms']}ms"
            )
            if perf["success_rate"] < 80:
                suggestions.append(f"  - 💡 建议：成功率低于80%，需排查工具实现或参数校验逻辑")
            if perf["avg_duration_ms"] > 5000:
                suggestions.append(f"  - 💡 建议：平均耗时超过5秒，考虑优化数据库查询或添加缓存")
        suggestions.append("")

    # 4. 出错工具Top
    if stats.get("error_tool_breakdown"):
        suggestions.append("## 高频出错工具")
        sorted_error_tools = sorted(stats["error_tool_breakdown"].items(),
                                    key=lambda x: x[1], reverse=True)
        for name, count in sorted_error_tools[:5]:
            suggestions.append(f"- **{name}**: {count}次错误")
        suggestions.append("")

    # 5. 总体健康度评估
    health = _assess_health(stats)
    suggestions.append("## 总体健康度")
    suggestions.append(f"**{health['level']}** — {health['description']}\n")

    return "\n".join(suggestions)


def _get_error_suggestion(category, count):
    """根据错误类别返回优化建议

    Args:
        category: 错误类别
        count: 出现次数

    Returns:
        str: 优化建议文本
    """
    suggestions = {
        "sql_error": "检查SQL字段名是否正确，使用diag_schema.py诊断表结构",
        "field_error": "核对ERPNext DocType字段名，避免使用不存在的字段",
        "serialization": "在json.dumps中添加default=str参数处理date/Decimal类型",
        "permission": "检查用户角色权限，或使用ignore_permissions=True",
        "timeout": "优化长时间操作，考虑异步处理或增加超时配置",
        "llm_error": "检查LLM API配置和请求格式，确认reasoning_content正确回传",
        "tool_execution": "排查工具实现逻辑，增加参数校验和异常处理",
        "connection": "检查数据库连接池和网络配置",
        "argument_error": "增强参数校验，添加默认值和类型转换",
    }
    return suggestions.get(category, "需人工分析具体错误日志")


def _assess_health(stats):
    """评估系统总体健康度

    Args:
        stats: 统计数据

    Returns:
        dict: {level: 健康等级, description: 描述}
    """
    success_rate = stats["tool_success_rate"]
    critical = stats["critical_errors"]

    if critical > 5 or success_rate < 60:
        return {"level": "🔴 不健康", "description": "存在严重问题，需立即处理"}
    if critical > 0 or success_rate < 80:
        return {"level": "🟡 需关注", "description": "存在可改进项，建议按优先级修复"}
    if success_rate < 95:
        return {"level": "🟢 良好", "description": "系统运行良好，有少量可优化项"}
    return {"level": "🟢 优秀", "description": "系统运行优秀，无显著问题"}


def _mark_logs_resolved(period_start, period_end):
    """标记周期内的日志为已分析（resolved=1）

    避免同一条日志被多次分析统计。

    Args:
        period_start: 周期开始时间
        period_end: 周期结束时间
    """
    # 批量标记交互日志
    frappe.db.sql("""
        UPDATE `tabAI Interaction Log`
        SET resolved = 1
        WHERE timestamp BETWEEN %s AND %s AND resolved = 0
    """, (period_start, period_end))

    # 批量标记错误日志
    frappe.db.sql("""
        UPDATE `tabAI Error Log`
        SET resolved = 1, resolved_at = NOW()
        WHERE timestamp BETWEEN %s AND %s AND resolved = 0
    """, (period_start, period_end))

    frappe.db.commit()


@frappe.whitelist()
def trigger_analysis_manually():
    """手动触发分析（供管理员在后台手动调用）

    Returns:
        dict: {success: bool, record_id: str, message: str}
    """
    try:
        record_id = run_periodic_analysis()
        return {"success": True, "record_id": record_id, "message": "分析完成，请查看AI Optimization Record"}
    except Exception as e:
        return {"success": False, "message": str(e)}


@frappe.whitelist()
def get_latest_analysis():
    """获取最近一次分析报告

    Returns:
        dict: 最新分析记录的摘要信息
    """
    latest = frappe.get_all(
        "AI Optimization Record",
        filters={"status": "completed"},
        fields=["name", "analysis_period_start", "analysis_period_end",
                "total_interactions", "total_tool_calls", "tool_success_rate",
                "total_errors", "critical_errors", "optimization_suggestions", "generated_at"],
        order_by="generated_at desc",
        limit=1,
    )
    if latest:
        return latest[0]
    return {"message": "暂无已完成的分析报告"}
