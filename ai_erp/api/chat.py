"""对话API - 接收用户消息并返回AI回复（Agent架构）"""

import json
import frappe
from ai_erp.ai import context_manager
from ai_erp.ai.agent import Agent
from ai_erp.ai.prompt_templates import build_confirmation_preview
from ai_erp.ai import tool_executor

# 导入工具模块以触发注册
from ai_erp.tools import item_tools, customer_tools, stock_tools, sales_order_tools
from ai_erp.tools import purchase_order_tools, stock_entry_tools, accounting_tools
from ai_erp.tools import customer_management_tools, supplier_tools, bank_account_tools
from ai_erp.tools import account_management_tools, expense_tools, item_management_tools
from ai_erp.tools import warehouse_tools, sales_process_tools


@frappe.whitelist(allow_guest=True)
def send_message(message, conversation_id=None):
    """发送消息给AI助手（Agent架构）

    Args:
        message: 用户消息文本
        conversation_id: 对话ID（可选，不传则新建会话）

    Returns:
        dict: {
            "conversation_id": str,
            "message": str,          # 最终回复
            "steps": list,           # 执行步骤（用于前端显示中间过程）
            "need_confirmation": bool,
        }
    """
    # 创建或获取对话
    if not conversation_id:
        conversation_id = context_manager.create_conversation()

    # 保存用户消息
    context_manager.add_message(conversation_id, "user", message)

    # 检查是否在等待确认
    pending = context_manager.get_pending_action(conversation_id)
    if pending:
        return _handle_confirmation(message, conversation_id, pending)

    # 获取历史消息（不包含tool_calls，避免格式问题）
    history = context_manager.get_history(conversation_id, limit=20)

    # 使用Agent处理
    agent = Agent(conversation_id=conversation_id)
    result = agent.run(message, history=history)

    # 处理结果
    if result["need_confirmation"] and result["pending_action"]:
        # 需要确认，保存待执行操作
        context_manager.set_pending_action(
            conversation_id,
            result["pending_action"],
        )

    # 保存最终回复
    context_manager.add_message(conversation_id, "assistant", result["answer"])

    return {
        "conversation_id": conversation_id,
        "message": result["answer"],
        "need_confirmation": result["need_confirmation"],
    }


def _handle_confirmation(message, conversation_id, pending_action):
    """处理用户的确认/取消/修改指令

    Args:
        message: 用户消息
        conversation_id: 对话ID
        pending_action: 待确认的操作

    Returns:
        dict: 回复结果
    """
    msg_lower = message.lower().strip()

    # 确认
    if msg_lower in ("确认", "好的", "提交", "yes", "ok", "y", "确认提交", "是"):
        return _confirm_and_execute(conversation_id, pending_action)

    # 取消
    if msg_lower in ("取消", "算了", "不要了", "no", "cancel", "否"):
        return _cancel_action(conversation_id)

    # 用户说其他内容，清除待确认状态，继续对话
    context_manager.clear_pending_action(conversation_id)

    # 继续用Agent处理
    history = context_manager.get_history(conversation_id, limit=20)
    agent = Agent(conversation_id=conversation_id)
    result = agent.run(message, history=history)

    if result["need_confirmation"] and result["pending_action"]:
        context_manager.set_pending_action(
            conversation_id,
            result["pending_action"],
        )

    context_manager.add_message(conversation_id, "assistant", result["answer"])

    return {
        "conversation_id": conversation_id,
        "message": result["answer"],
        "need_confirmation": result["need_confirmation"],
    }


def _confirm_and_execute(conversation_id, pending_action):
    """确认并执行操作

    Args:
        conversation_id: 对话ID
        pending_action: 待执行的操作

    Returns:
        dict: 执行结果
    """
    steps = []

    # 执行工具
    action_step = {
        "type": "action",
        "content": f"正在执行: {pending_action['tool']}",
        "status": "running",
        "detail": {"tool": pending_action["tool"], "params": pending_action["params"]},
    }
    steps.append(action_step)

    result = tool_executor.execute_tool(
        pending_action["tool"],
        pending_action["params"],
        conversation_id,
    )

    action_step["status"] = "completed" if result["success"] else "error"
    action_step["detail"]["result"] = result.get("result", {})

    # 清除待确认操作
    context_manager.clear_pending_action(conversation_id)

    # 生成回复
    if result["success"]:
        reply = f"✅ 操作成功！\n单据类型: {result['result'].get('doctype', '')}\n单据编号: {result['result'].get('docname', result['result'].get('name', ''))}"
    else:
        reply = f"❌ 操作失败: {result.get('error', '未知错误')}"

    answer_step = {
        "type": "answer",
        "content": reply,
        "status": "completed",
        "detail": {},
    }
    steps.append(answer_step)

    # 保存回复
    context_manager.add_message(conversation_id, "assistant", reply)

    return {
        "conversation_id": conversation_id,
        "message": reply,
        "steps": steps,
        "need_confirmation": False,
    }


def _cancel_action(conversation_id):
    """取消待执行的操作

    Args:
        conversation_id: 对话ID

    Returns:
        dict: 结果
    """
    context_manager.clear_pending_action(conversation_id)

    reply = "操作已取消"
    context_manager.add_message(conversation_id, "assistant", reply)

    return {
        "conversation_id": conversation_id,
        "message": reply,
        "steps": [
            {
                "type": "action",
                "content": "操作已取消",
                "status": "completed",
                "detail": {},
            }
        ],
        "need_confirmation": False,
    }


@frappe.whitelist(allow_guest=True)
def get_history(conversation_id, limit=50):
    """获取对话历史"""
    messages = context_manager.get_history(conversation_id, limit=limit)
    return {"conversation_id": conversation_id, "messages": messages}


@frappe.whitelist(allow_guest=True)
def list_conversations():
    """列出用户的对话"""
    conversations = frappe.get_all(
        "AI Conversation",
        filters={"user": frappe.session.user},
        fields=["name", "conversation_id", "status", "started_at", "message_count"],
        order_by="creation desc",
        limit=20,
    )
    return {"conversations": conversations}


@frappe.whitelist(allow_guest=True)
def confirm_action(conversation_id):
    """确认待执行的操作"""
    pending = context_manager.get_pending_action(conversation_id)

    if not pending:
        return {
            "success": False,
            "error": "没有待确认的操作",
        }

    result = _confirm_and_execute(conversation_id, pending)
    return {
        "success": True,
        "message": result["message"],
        "steps": result["steps"],
    }


@frappe.whitelist(allow_guest=True)
def cancel_action(conversation_id):
    """取消待执行的操作"""
    result = _cancel_action(conversation_id)
    return {
        "success": True,
        "message": result["message"],
    }


@frappe.whitelist(allow_guest=True)
def new_conversation():
    """创建新对话"""
    conversation_id = context_manager.create_conversation()
    return {
        "conversation_id": conversation_id,
    }


@frappe.whitelist(allow_guest=True)
def delete_conversation(conversation_id):
    """删除对话"""
    context_manager.delete_conversation(conversation_id)
    return {"success": True}


@frappe.whitelist(allow_guest=True)
def verify_tools():
    """验证所有工具是否注册成功"""
    from ai_erp.ai import tool_registry
    tools = tool_registry.get_all_tools()
    return {
        "tool_count": len(tools),
        "tool_names": [t["name"] for t in tools],
        "tools": tools,
    }
