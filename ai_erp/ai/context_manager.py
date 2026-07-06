"""对话上下文管理 - 管理多轮对话的状态和历史"""

import json
import frappe
from datetime import datetime


def create_conversation(user=None, customer=None):
    """创建新的对话会话
    
    Args:
        user: 用户ID
        customer: 客户ID（可选）
    
    Returns:
        str: 对话ID
    """
    conv = frappe.get_doc({
        "doctype": "AI Conversation",
        "user": user or frappe.session.user,
        "customer": customer,
        "status": "Active",
        "started_at": frappe.utils.now(),
    })
    conv.insert(ignore_permissions=True)
    return conv.name


def get_conversation(conversation_id):
    """获取对话会话信息
    
    Args:
        conversation_id: 对话ID
    
    Returns:
        Document: 对话文档对象
    """
    return frappe.get_doc("AI Conversation", conversation_id)


def add_message(conversation_id, role, content, intent=None, entities=None, tool_calls=None):
    """向对话添加消息
    
    Args:
        conversation_id: 对话ID
        role: 消息角色 (user/assistant/system/tool)
        content: 消息内容
        intent: 识别的意图
        entities: 抽取的实体
        tool_calls: 工具调用信息
    
    Returns:
        str: 消息ID
    """
    msg = frappe.get_doc({
        "doctype": "AI Conversation Message",
        "conversation": conversation_id,
        "role": role,
        "content": content,
        "intent": intent,
        "entities": json.dumps(entities) if entities else None,
        "tool_calls": json.dumps(tool_calls) if tool_calls else None,
        "created_at": frappe.utils.now(),
    })
    msg.insert(ignore_permissions=True)
    
    # 更新对话的消息计数
    _update_message_count(conversation_id)
    return msg.name


def get_history(conversation_id, limit=100):
    """获取对话历史消息（支持智能压缩）

    策略：
    1. 优先返回最近的消息（最多limit条）
    2. 当消息总数超过阈值时，保留最早的几条+最近的大部分，中间用摘要替代
    3. 确保上下文长度可控，避免LLM token超限

    Args:
        conversation_id: 对话ID
        limit: 最大返回消息数（默认100，支持超长对话）

    Returns:
        list: 消息列表 [{"role": ..., "content": ...}]
    """
    # 获取全部消息（按时间正序）
    all_messages = frappe.get_all(
        "AI Conversation Message",
        filters={"conversation": conversation_id},
        fields=["role", "content", "tool_calls", "created_at"],
        order_by="creation asc",
    )

    # 如果消息数不超过limit，直接返回全部
    if len(all_messages) <= limit:
        return _convert_to_llm_messages(all_messages)

    # 消息数超过limit，执行压缩策略：
    # 保留最早的3条（建立上下文）+ 最近(limit-4)条 + 中间用摘要消息替代
    head_count = 3
    tail_count = limit - head_count - 1  # -1留给摘要消息
    head_messages = all_messages[:head_count]
    tail_messages = all_messages[-tail_count:]
    middle_messages = all_messages[head_count:-tail_count]

    # 构建中间部分的摘要
    summary = _summarize_middle_messages(middle_messages)

    # 组合：head + 摘要 + tail
    compressed = head_messages + [{"role": "system", "content": summary}] + tail_messages

    return _convert_to_llm_messages(compressed)


def _summarize_middle_messages(messages):
    """对中间消息生成摘要，用于上下文压缩

    Args:
        messages: 需要摘要的消息列表

    Returns:
        str: 摘要文本
    """
    user_msgs = [m for m in messages if m["role"] == "user"]
    assistant_msgs = [m for m in messages if m["role"] == "assistant"]

    # 提取用户问题和AI回复的关键信息
    user_questions = [m["content"][:100] for m in user_msgs if m.get("content")]
    assistant_replies = [m["content"][:100] for m in assistant_msgs if m.get("content")]

    summary_parts = [
        f"[上下文压缩] 以下是之前对话的摘要（共{len(messages)}条消息，用户{len(user_msgs)}条，助手{len(assistant_msgs)}条）：",
    ]
    if user_questions:
        summary_parts.append("用户之前询问过：")
        for q in user_questions[-5:]:  # 最近5个问题
            summary_parts.append(f"  - {q}")
    if assistant_replies:
        summary_parts.append("助手回复要点：")
        for r in assistant_replies[-3:]:  # 最近3个回复
            summary_parts.append(f"  - {r}")

    return "\n".join(summary_parts)


def _convert_to_llm_messages(messages):
    """将数据库消息记录转换为LLM消息格式

    关键：如果assistant消息有tool_calls，将工具调用摘要附加到content中，
    让AI在下一轮对话时知道之前调用了什么工具，避免重复查询。

    Args:
        messages: 数据库查询结果列表

    Returns:
        list: LLM格式的消息列表
    """
    history = []
    for msg in messages:
        entry = {"role": msg["role"], "content": msg["content"] or ""}
        # 如果assistant消息有工具调用，附加摘要到content
        # 这样AI能看到"我之前调用过xxx工具"，避免重复查询
        if msg.get("tool_calls") and msg["role"] == "assistant":
            try:
                tool_calls = json.loads(msg["tool_calls"]) if isinstance(msg["tool_calls"], str) else msg["tool_calls"]
                if tool_calls:
                    tool_summary = "\n\n[本轮调用的工具: " + ", ".join(
                        tc.get("name", "unknown") for tc in tool_calls
                    ) + "]"
                    entry["content"] = entry["content"] + tool_summary
            except Exception:
                pass
        history.append(entry)
    return history


def set_pending_action(conversation_id, action):
    """设置待确认的操作
    
    Args:
        conversation_id: 对话ID
        action: 待确认操作 {"tool": ..., "params": ..., "preview": ...}
    """
    conv = frappe.get_doc("AI Conversation", conversation_id)
    conv.pending_action = json.dumps(action, ensure_ascii=False)
    conv.current_state = "WAITING_CONFIRMATION"
    conv.save(ignore_permissions=True)


def get_pending_action(conversation_id):
    """获取待确认的操作
    
    Args:
        conversation_id: 对话ID
    
    Returns:
        dict or None: 待确认操作，无则返回None
    """
    conv = frappe.get_doc("AI Conversation", conversation_id)
    # 提前返回：无待确认操作
    if not conv.pending_action:
        return None
    return json.loads(conv.pending_action)


def clear_pending_action(conversation_id):
    """清除待确认的操作
    
    Args:
        conversation_id: 对话ID
    """
    conv = frappe.get_doc("AI Conversation", conversation_id)
    conv.pending_action = None
    conv.current_state = "IDLE"
    conv.save(ignore_permissions=True)


def end_conversation(conversation_id):
    """结束对话会话
    
    Args:
        conversation_id: 对话ID
    """
    conv = frappe.get_doc("AI Conversation", conversation_id)
    conv.status = "Completed"
    conv.ended_at = frappe.utils.now()
    conv.save(ignore_permissions=True)


def _update_message_count(conversation_id):
    """更新对话的消息计数
    
    Args:
        conversation_id: 对话ID
    """
    count = frappe.db.count("AI Conversation Message", {"conversation": conversation_id})
    frappe.db.set_value("AI Conversation", conversation_id, "message_count", count)
