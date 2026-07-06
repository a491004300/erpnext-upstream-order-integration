# -*- coding: utf-8 -*-
"""账号级长上下文记忆管理模块

核心设计理念：
- 每个用户账号维护一份持久化记忆文件（AI User Memory DocType）
- 记忆包含：用户性格、沟通风格、业务背景、历史交互摘要
- 对话开始时，记忆被注入到system prompt，让大模型"记住"用户
- 对话结束后，更新统计数据和交互摘要
- 使用1M上下文模型，记忆尽可能详细，仅在上下文满时压缩

记忆注入方式：
  system_prompt + 记忆上下文 → 作为第一条system消息

记忆更新策略：
  - 统计数据：每次对话结束立即更新（轻量）
  - 交互摘要：每N轮对话后用LLM生成更新（重量，避免频繁调用）
  - 性格/偏好：由LLM在摘要更新时一并分析提取
"""

import json
import frappe
from frappe.utils import now


def get_or_create_user_memory(user=None):
    """获取或创建用户记忆文档

    每个用户只有一条记忆记录（按user字段唯一命名）。
    首次访问时自动创建空记忆。

    Args:
        user: 用户ID，默认当前session用户

    Returns:
        Document: AI User Memory 文档对象
    """
    user = user or frappe.session.user
    # 尝试按user字段查询已有记忆
    existing = frappe.db.get_value("AI User Memory", {"user": user}, "name")
    if existing:
        return frappe.get_doc("AI User Memory", existing)

    # 创建新记忆文档（首次访问）
    memory = frappe.get_doc({
        "doctype": "AI User Memory",
        "user": user,
        "personality": "",
        "communication_style": "",
        "business_background": "",
        "frequent_topics": "",
        "preferred_language": "中文",
        "interaction_summary": "",
        "total_conversations": 0,
        "total_messages": 0,
        "total_tool_calls": 0,
        "last_conversation_at": None,
        "memory_text": "",
        "last_updated": now(),
    })
    memory.insert(ignore_permissions=True)
    return memory


def build_memory_context(user=None):
    """构建记忆上下文文本，用于注入到system prompt

    将用户的性格、偏好、业务背景等信息组织成一段连贯文本，
    作为大模型的"长期记忆"。

    重要：每次都重新构建，不用缓存
    避免旧的memory_text缓存（可能含具体对话内容）导致大模型重复执行历史查询

    如果记忆为空（新用户），返回空字符串，不注入。

    Args:
        user: 用户ID

    Returns:
        str: 记忆上下文文本（可能为空）
    """
    try:
        memory = get_or_create_user_memory(user)
    except Exception:
        # 记忆系统出错不应阻断对话
        return ""

    # 每次都重新构建，确保不含旧的 interaction_summary 内容
    # _compose_memory_text 已移除 interaction_summary 注入，只保留抽象特征
    text = _compose_memory_text(memory)
    return text


def _compose_memory_text(memory):
    """将记忆各字段组合成连贯文本

    重要原则：只注入抽象的用户特征，不注入具体对话内容
    避免大模型把历史查询指令当作当前请求而重复执行

    Args:
        memory: AI User Memory 文档对象

    Returns:
        str: 组合后的记忆文本
    """
    parts = []

    # 用户性格
    if memory.personality and memory.personality.strip():
        parts.append("【用户性格特征】\n" + memory.personality.strip())

    # 沟通风格
    if memory.communication_style and memory.communication_style.strip():
        parts.append("【沟通风格偏好】\n" + memory.communication_style.strip())

    # 业务背景
    if memory.business_background and memory.business_background.strip():
        parts.append("【业务背景】\n" + memory.business_background.strip())

    # 常问主题（抽象主题词，非具体对话内容）
    if memory.frequent_topics and memory.frequent_topics.strip():
        parts.append("【常询问主题】\n" + memory.frequent_topics.strip())

    # 注意：不注入 interaction_summary
    # interaction_summary 可能包含具体对话记录，会导致大模型重复执行历史查询
    # 如需注入历史摘要，仅由 update_memory_summary_with_llm 生成的抽象偏好才安全

    if not parts:
        return ""

    # 组合成完整记忆文本
    header = f"=== 用户长期记忆（累计对话{memory.total_conversations}次，消息{memory.total_messages}条） ==="
    return header + "\n\n" + "\n\n".join(parts) + "\n\n=== 记忆结束 ===\n请基于以上用户记忆，提供更个性化、更贴合用户习惯的回复。"


def update_conversation_stats(user, conversation_id, message_count=0, tool_call_count=0):
    """对话结束后更新用户记忆的统计数据

    轻量操作，每次对话结束都执行：
    - 累加对话次数、消息数、工具调用数
    - 更新最后对话时间

    注意：不追加具体对话内容到 interaction_summary
    避免大模型在 system prompt 中看到历史查询指令而重复执行
    interaction_summary 仅由 update_memory_summary_with_llm 生成抽象偏好总结

    Args:
        user: 用户ID
        conversation_id: 对话ID
        message_count: 本次对话消息数
        tool_call_count: 工具调用数
    """
    try:
        memory = get_or_create_user_memory(user)

        # 累加统计数据
        memory.total_conversations = (memory.total_conversations or 0) + 1
        memory.total_messages = (memory.total_messages or 0) + message_count
        memory.total_tool_calls = (memory.total_tool_calls or 0) + tool_call_count
        memory.last_conversation_at = now()

        # 不再追加具体对话记录到 interaction_summary
        # 原因：interaction_summary 会通过 build_memory_context 注入 system prompt
        # 如果包含具体查询指令（如"帮我查客户总数"），大模型会误以为是当前请求而重复执行
        # interaction_summary 仅由 LLM 分析时生成抽象偏好总结

        # 重建memory_text（仅含抽象特征，不含具体对话内容）
        memory.memory_text = _compose_memory_text(memory)
        memory.last_updated = now()
        memory.save(ignore_permissions=True)
    except Exception:
        # 记忆更新失败不应影响主流程
        pass


def _build_conversation_record(conversation_id, message_count, tool_call_count):
    """构建单次对话的简要记录文本

    从AI Conversation和AI Task Summary中提取本次对话的关键信息。

    Args:
        conversation_id: 对话ID
        message_count: 消息数
        tool_call_count: 工具调用数

    Returns:
        str: 对话记录文本
    """
    try:
        # 获取对话文档
        conv = frappe.get_doc("AI Conversation", conversation_id)
        started = conv.started_at or ""

        # 获取任务摘要（如果有）
        task_summaries = frappe.get_all(
            "AI Task Summary",
            filters={"conversation": conversation_id},
            fields=["user_message", "status", "tool_call_count"],
            order_by="creation asc",
            limit=1,
        )

        if task_summaries:
            ts = task_summaries[0]
            user_msg = (ts.get("user_message") or "")[:200]
            status = ts.get("status") or ""
            return f"[{started}] 对话: {user_msg} | 状态: {status} | 消息{message_count}条 | 工具{tool_call_count}次"
        else:
            return f"[{started}] 对话 | 消息{message_count}条 | 工具{tool_call_count}次"
    except Exception:
        return None


def update_memory_summary_with_llm(user, conversation_id):
    """用大模型分析并更新用户记忆摘要（重量操作）

    当交互摘要累积到一定长度，或对话次数达到阈值时，
    调用大模型重新生成精炼的记忆摘要，提取：
    - 用户性格特征
    - 沟通风格偏好
    - 业务背景
    - 常问主题

    此函数为可选调用，避免频繁消耗LLM资源。
    触发条件：交互摘要长度 > 15000字符 或 对话次数 % 10 == 0

    Args:
        user: 用户ID
        conversation_id: 最近对话ID
    """
    try:
        memory = get_or_create_user_memory(user)

        # 触发条件检查
        summary_len = len(memory.interaction_summary or "")
        if summary_len < 15000 and (memory.total_conversations or 0) % 10 != 0:
            return

        # 延迟导入避免循环依赖
        from ai_erp.ai.llm_service import call_llm
        from ai_erp.ai.prompt_templates import get_ai_settings

        # 构建分析提示词
        analysis_prompt = _build_memory_analysis_prompt(memory)

        # 调用大模型分析
        ai_settings = get_ai_settings()
        result = call_llm(
            messages=[
                {"role": "system", "content": "你是一个用户行为分析师，根据用户的历史交互记录，分析用户的性格特征、沟通风格、业务背景和常问主题。请用简洁的中文输出分析结果。"},
                {"role": "user", "content": analysis_prompt},
            ],
            model=ai_settings.get("model", "deepseek-chat"),
            temperature=0.3,
        )

        if result and result.get("message"):
            analysis = result["message"]
            # 解析大模型返回的分析结果（期望JSON格式）
            _apply_analysis_to_memory(memory, analysis)

            # 重建memory_text
            memory.memory_text = _compose_memory_text(memory)
            memory.last_updated = now()
            memory.save(ignore_permissions=True)
    except Exception:
        # LLM分析失败不影响主流程
        pass


def _build_memory_analysis_prompt(memory):
    """构建记忆分析提示词

    关键约束：分析结果必须是抽象的用户特征，不能包含具体对话指令
    避免大模型把历史查询当作当前请求而重复执行

    Args:
        memory: AI User Memory 文档对象

    Returns:
        str: 分析提示词
    """
    parts = ["请分析以下用户的历史交互记录，提取用户的性格特征、沟通风格、业务背景和常问主题。"]
    parts.append(f"\n用户累计对话次数: {memory.total_conversations}")
    parts.append(f"累计消息数: {memory.total_messages}")
    parts.append(f"累计工具调用数: {memory.total_tool_calls}")
    parts.append(f"偏好语言: {memory.preferred_language}")

    if memory.personality:
        parts.append(f"\n已有性格描述（可补充完善）:\n{memory.personality}")
    if memory.interaction_summary:
        parts.append(f"\n历史交互记录（仅供分析参考，不要原样保留）:\n{memory.interaction_summary[:10000]}")

    parts.append("\n重要约束：")
    parts.append("- 分析结果必须是抽象的用户特征描述，不能包含具体的查询指令或对话内容")
    parts.append("- 例如可以写'用户经常关注库存和订单管理'，不能写'用户曾要求查询客户总数'")
    parts.append("- interaction_summary 字段应是对用户偏好的抽象总结，不是对话记录的堆叠")

    parts.append("\n请输出JSON格式，包含以下字段：")
    parts.append('{"personality": "性格特征描述（抽象）", "communication_style": "沟通风格（抽象）", "business_background": "业务背景（抽象）", "frequent_topics": "常问主题类别（每行一个，如：库存管理、订单查询）", "interaction_summary": "用户偏好总结（抽象描述，不含具体对话指令）"}')
    return "\n".join(parts)


def _apply_analysis_to_memory(memory, analysis_text):
    """将大模型分析结果应用到记忆文档

    尝试解析JSON格式的分析结果，更新对应字段。
    如果解析失败，将整个文本作为interaction_summary。

    Args:
        memory: AI User Memory 文档对象
        analysis_text: 大模型返回的分析文本
    """
    try:
        # 尝试提取JSON部分
        import re
        json_match = re.search(r'\{[\s\S]*\}', analysis_text)
        if json_match:
            data = json.loads(json_match.group())
            # 更新各字段（仅当分析结果非空时）
            if data.get("personality"):
                memory.personality = data["personality"]
            if data.get("communication_style"):
                memory.communication_style = data["communication_style"]
            if data.get("business_background"):
                memory.business_background = data["business_background"]
            if data.get("frequent_topics"):
                memory.frequent_topics = data["frequent_topics"]
            if data.get("interaction_summary"):
                memory.interaction_summary = data["interaction_summary"]
        else:
            # JSON解析失败，直接作为摘要
            memory.interaction_summary = analysis_text[:20000]
    except (json.JSONDecodeError, Exception):
        # 解析失败，保留原摘要
        pass


def add_frequent_topic(user, topic):
    """添加常问主题

    将用户询问的新主题添加到frequent_topics字段。
    自动去重，避免重复记录。

    Args:
        user: 用户ID
        topic: 主题关键词
    """
    try:
        memory = get_or_create_user_memory(user)
        existing_topics = (memory.frequent_topics or "").strip().split("\n")
        existing_topics = [t.strip() for t in existing_topics if t.strip()]

        # 去重检查（模糊匹配）
        topic_lower = topic.lower().strip()
        for existing in existing_topics:
            if topic_lower in existing.lower() or existing.lower() in topic_lower:
                return  # 已有类似主题，不重复添加

        existing_topics.append(topic)
        memory.frequent_topics = "\n".join(existing_topics[-50:])  # 最多保留50个主题
        memory.memory_text = _compose_memory_text(memory)
        memory.last_updated = now()
        memory.save(ignore_permissions=True)
    except Exception:
        pass
