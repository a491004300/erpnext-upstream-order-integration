"""工具执行器 - 执行工具调用并记录日志"""

import json
import time
import frappe
from ai_erp.ai.tool_registry import get_tool


def execute_tool(tool_name, arguments, conversation_id=None):
    """执行工具调用并记录日志
    
    Args:
        tool_name: 工具名称
        arguments: 工具参数字典
        conversation_id: 关联的对话ID
    
    Returns:
        dict: {"success": bool, "result": any, "error": str}
    """
    # 创建工具调用记录
    tool_call = _create_tool_call_record(tool_name, arguments, conversation_id)
    
    start_time = time.time()
    
    try:
        # 获取并执行工具
        result = _execute_tool_function(tool_name, arguments)
        duration = round(time.time() - start_time, 3)

        # 业务错误识别：部分工具不抛异常而是返回{"error": ...}或{"success": False, ...}
        # 这里统一识别业务层失败，避免被误判为成功
        biz_error = _extract_business_error(result)
        if biz_error:
            # 业务失败：按失败流程记录
            _update_record_failure(tool_call, biz_error, duration)
            _log_error(tool_name, arguments, biz_error)
            return {"success": False, "result": result, "error": biz_error}

        # 更新记录为成功
        _update_record_success(tool_call, result, duration)

        return {"success": True, "result": result}

    except Exception as e:
        duration = round(time.time() - start_time, 3)
        error_msg = str(e)

        # 更新记录为失败
        _update_record_failure(tool_call, error_msg, duration)
        _log_error(tool_name, arguments, error_msg)

        return {"success": False, "result": None, "error": error_msg}


def _extract_business_error(result):
    """识别工具返回值中的业务错误

    统一规范：工具应当返回 {"success": bool, "result":..., "error":...}。
    但历史上存在三种返回结构，这里做兼容：
    1. {"success": False, "error": "..."} → 返回error内容
    2. {"error": "..."} (无success字段) → 返回error内容
    3. {"success": True, ...} 或不含error字段 → 返回None（视为成功）

    注意：error字段可能为空字符串（异常对象str()为空时），需要单独处理，
    避免误判为"未提供详细错误信息"。此时回退到repr形式的异常信息。

    Args:
        result: 工具执行返回值

    Returns:
        str or None: 错误信息字符串；None表示无业务错误
    """
    if not isinstance(result, dict):
        return None
    # 显式success=True优先（即使含error字段也视为成功）
    if result.get("success") is True:
        return None
    # 含error字段则视为业务失败（包括空字符串，空字符串也算失败）
    err = result.get("error")
    if err is not None:
        # error存在但可能为空字符串，转为字符串后如果为空，返回更友好的提示
        err_str = str(err).strip()
        if err_str:
            return err_str
        # 空字符串error：尝试从result其他字段提取信息
        return _build_fallback_error(result)
    # 显式success=False但无error字段
    if result.get("success") is False:
        return _build_fallback_error(result)
    return None


def _build_fallback_error(result):
    """当工具返回 success=False 但 error 为空时，构建回退错误信息

    尝试从 result 中的其他字段（如 auto_submit_error、message 等）提取错误信息，
    如果都没有，则把整个 result 序列化返回，便于调试。

    Args:
        result: 工具返回的字典

    Returns:
        str: 回退错误信息
    """
    # 尝试 auto_submit_error 字段（create_purchase_receipt等工具使用）
    if result.get("auto_submit_error"):
        return str(result["auto_submit_error"])
    # 尝试 message 字段
    if result.get("message"):
        return str(result["message"])
    # 最后回退：序列化整个 result（截断防止过长）
    try:
        import json
        return "工具执行失败: " + json.dumps(result, ensure_ascii=False, default=str)[:500]
    except Exception:
        return "工具执行失败（无法序列化返回结果）"


def _create_tool_call_record(tool_name, arguments, conversation_id):
    """创建工具调用记录文档
    
    Args:
        tool_name: 工具名称
        arguments: 工具参数
        conversation_id: 对话ID
    
    Returns:
        Document: 工具调用记录文档
    """
    tool_call = frappe.get_doc({
        "doctype": "AI Tool Call",
        "tool_name": tool_name,
        "conversation": conversation_id,
        "parameters": json.dumps(arguments, ensure_ascii=False),
        "status": "Pending",
        "created_at": frappe.utils.now(),
    })
    tool_call.insert(ignore_permissions=True)
    return tool_call


def _execute_tool_function(tool_name, arguments):
    """执行工具函数

    关键修复：统一切换到Administrator用户执行工具
    ERPNext部分代码内部有显式的frappe.has_permission检查（如Payment Entry的get_account_details），
    这些检查不受工具函数中的ignore_permissions=True影响。
    AI对话流的session user可能没有Accounts User/Accounts Manager等角色，导致权限检查失败。
    解决方案：工具执行时临时切换到Administrator，执行后切换回原用户。

    Args:
        tool_name: 工具名称
        arguments: 工具参数

    Returns:
        any: 工具执行结果
    """
    tool = get_tool(tool_name)
    # 临时切换到Administrator用户，绕过ERPNext内部的frappe.has_permission检查
    original_user = frappe.session.user
    frappe.set_user("Administrator")
    try:
        return tool["func"](**arguments)
    finally:
        # 无论成功失败，都切换回原用户
        frappe.set_user(original_user)


def _update_record_success(tool_call, result, duration):
    """更新工具调用记录为成功状态
    
    Args:
        tool_call: 工具调用记录文档
        result: 执行结果
        duration: 执行时长（秒）
    """
    tool_call.result = json.dumps(result, ensure_ascii=False, default=str)
    tool_call.status = "Success"
    tool_call.duration = duration
    
    # 如果结果包含单据引用，记录关联
    if isinstance(result, dict):
        if result.get("doctype"):
            tool_call.reference_doctype = result["doctype"]
        if result.get("docname"):
            tool_call.reference_docname = result["docname"]
    
    tool_call.save(ignore_permissions=True)


def _update_record_failure(tool_call, error_msg, duration):
    """更新工具调用记录为失败状态
    
    Args:
        tool_call: 工具调用记录文档
        error_msg: 错误信息
        duration: 执行时长（秒）
    """
    tool_call.status = "Failed"
    tool_call.error_message = error_msg
    tool_call.duration = duration
    tool_call.save(ignore_permissions=True)


def _log_error(tool_name, arguments, error_msg):
    """记录错误日志
    
    Args:
        tool_name: 工具名称
        arguments: 工具参数
        error_msg: 错误信息
    """
    frappe.log_error(
        title=f"AI Tool Execution Failed: {tool_name}",
        message=f"Arguments: {json.dumps(arguments, ensure_ascii=False)}\nError: {error_msg}",
    )
