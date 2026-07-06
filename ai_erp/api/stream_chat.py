"""流式对话API - 真正的SSE流式输出，大模型自主工具调用（MCP服务化架构）

核心设计思路：
1. 大模型作为调度中心，自主理解用户需求并调用MCP服务工具
2. 后端只负责：转发流式输出、执行工具、把工具结果塞回去
3. 用户实时看到回复，边说边显示
4. 完整记录所有交互日志，用于后续分析优化提示词和MCP服务

关键技术：
- 使用werkzeug.wrappers.Response + generator实现真正的SSE流式输出
- Frappe的handler.py原生支持返回Response对象（第57行isinstance(data, Response)）
- generator惰性执行，前端逐步收到SSE事件，不是一次性返回
- 无超时限制，大模型处理复杂任务可能需要十几分钟
- 以done事件或连接断开为唯一结束条件
"""

import json
import time
import uuid
import sys
import os
import frappe
from frappe import _
from werkzeug.wrappers import Response

# 调试日志函数：写入文件（gunicorn不捕获stderr，用文件方式记录调试信息）
# 仅在AI_ERP_DEBUG环境变量设置时才记录，避免生产环境性能影响
_DEBUG_LOG = "/tmp/debug_stream.log"
_DEBUG_MODE = os.environ.get("AI_ERP_DEBUG", "").lower() in ("1", "true", "yes")
def _dbg(msg):
    """将调试信息写入/tmp/debug_stream.log文件（仅在AI_ERP_DEBUG开启时）"""
    if not _DEBUG_MODE:
        return
    with open(_DEBUG_LOG, "a", encoding="utf-8") as f:
        f.write(f"[{time.strftime('%H:%M:%S')}] {msg}\n")
from ai_erp.ai import llm_service
from ai_erp.ai import tool_executor
from ai_erp.ai.prompt_templates import get_system_prompt, get_ai_settings, is_tool_enabled
from ai_erp.ai import tool_registry
from ai_erp.ai import context_manager
from ai_erp.ai import memory_manager
from ai_erp.ai import debug_logger

# 导入工具模块以触发注册
from ai_erp.tools import item_tools, customer_tools, stock_tools, sales_order_tools
from ai_erp.tools import purchase_order_tools, stock_entry_tools, accounting_tools
from ai_erp.tools import customer_management_tools, supplier_tools, bank_account_tools
from ai_erp.tools import account_management_tools, expense_tools, item_management_tools
from ai_erp.tools import warehouse_tools, sales_process_tools
from ai_erp.tools import purchase_invoice_tools, financial_report_tools
from ai_erp.tools import employee_tools, document_action_tools


@frappe.whitelist(allow_guest=True)
def get_csrf_token():
    """获取CSRF Token（GET请求，不需要CSRF验证）

    供前端在POST请求前调用，获取当前session的有效csrf_token。
    解决Frappe页面缓存导致{{ csrf_token }}模板变量未渲染的问题。

    返回：{"csrf_token": "xxx"}
    """
    # 确保session中有csrf_token，没有则生成
    if not frappe.session.data.get("csrf_token"):
        frappe.session.data.csrf_token = frappe.generate_hash()
        frappe.session.update()
    return {"csrf_token": frappe.session.data.csrf_token}


@frappe.whitelist(allow_guest=True)
def get_debug_status():
    """查询debug模式状态（GET请求）

    返回debug模式是否开启、日志路径等信息，供前端判断是否回传渲染结果。
    """
    return debug_logger.get_debug_status()


@frappe.whitelist(allow_guest=True)
def log_render_result(conversation_id, render_html):
    """前端回传最终渲染结果（POST请求）

    前端在SSE流结束后，将最终展示给用户的HTML内容回传给后端记录。
    用于对比AI原始回复和前端渲染结果，定位undefined等问题的来源：
    - 如果AI原始回复正常但渲染结果有undefined → 前端渲染问题
    - 如果AI原始回复就有undefined → 大模型生成问题

    Args:
        conversation_id: 对话ID
        render_html: 前端最终渲染的HTML内容
    """
    if not conversation_id:
        return {"success": False, "error": "缺少conversation_id"}
    user = frappe.session.user
    debug_logger.log_render_result(user, conversation_id, render_html)
    return {"success": True, "message": "渲染结果已记录"}


@frappe.whitelist(allow_guest=True)
def stream_chat(message, conversation_id=None):
    """流式聊天接口（真正的SSE流式输出）

    使用werkzeug.wrappers.Response + generator实现真正的流式输出：
    - Frappe的handler.py在收到Response对象时直接返回，不进行JSON包装
    - generator惰性执行，前端逐步收到SSE事件
    - 无超时限制，以done事件或连接断开为唯一结束条件

    Args:
        message: 用户消息
        conversation_id: 对话ID

    返回：werkzeug Response对象（SSE流式响应）
    """
    # ========== 第1步：在函数内部完成所有数据库准备工作 ==========
    # 这样generator执行时，数据库准备工作已经完成
    # 创建或获取对话
    if not conversation_id:
        conversation_id = context_manager.create_conversation()

    # 获取当前登录用户（用于debug日志）
    _current_user = frappe.session.user

    # Debug日志：记录用户输入和会话开始
    debug_logger.log_system(_current_user, conversation_id, f"对话开始，用户输入: {message[:200]}")
    debug_logger.log_user_input(_current_user, conversation_id, message)

    # 先获取历史消息（此时还不包含当前用户消息，避免重复）
    history = context_manager.get_history(conversation_id, limit=100)

    # 保存用户消息到数据库
    context_manager.add_message(conversation_id, "user", message)
    frappe.db.commit()  # 确保user消息立即持久化

    # 记录用户消息到交互日志
    _log_interaction(conversation_id, "user", message)

    # 获取所有工具（按服务开关过滤）
    all_tools = tool_registry.get_all_tools()
    tools = [t for t in all_tools if is_tool_enabled(t["name"])]

    # 初始化消息列表：系统提示 + 用户记忆 + 历史 + 当前用户消息
    # 账号级长上下文记忆：加载用户性格和历史交互摘要，注入到system prompt
    # 让大模型"记住"用户的偏好和历史，实现跨对话个性化服务
    system_prompt = get_system_prompt()
    memory_context = memory_manager.build_memory_context()
    if memory_context:
        system_prompt = system_prompt + "\n\n" + memory_context

    messages = [
        {"role": "system", "content": system_prompt},
        *history,
        {"role": "user", "content": message},
    ]

    # ========== 第2步：创建generator函数，实现真正的流式输出 ==========
    def generate():
        """SSE事件生成器

        惰性执行：只有当前端开始读取Response时，才会执行此函数
        每yield一次，前端就收到一个SSE事件
        异常处理策略：
        - 大模型API错误：发送error事件，尝试保存已生成内容
        - 连接断开(GeneratorExit)：保存已生成内容到数据库，静默退出
        - 其他异常：发送error事件并记录日志
        """
        collected_content = []  # 收集已生成的内容，用于异常时保存
        try:
            # 调用流式对话主循环，逐个yield SSE事件
            for chunk in _stream_conversation(messages, tools, conversation_id, message):
                # SSE事件是字符串，需要encode为bytes
                if isinstance(chunk, str):
                    # 收集content事件的内容，用于异常恢复
                    if '"type": "content"' in chunk or '"type":"content"' in chunk:
                        try:
                            event_data = json.loads(chunk.replace("data: ", "").strip())
                            collected_content.append(event_data.get("content", ""))
                        except Exception:
                            pass
                    yield chunk.encode('utf-8')
                else:
                    yield chunk
        except GeneratorExit:
            # 客户端断开连接（关闭浏览器/取消请求）
            # 保存已生成的内容到数据库，避免工作成果丢失
            partial_content = "".join(collected_content)
            if partial_content:
                try:
                    context_manager.add_message(conversation_id, "assistant", partial_content)
                    frappe.db.commit()  # generator中必须显式提交
                except Exception:
                    pass
            # GeneratorExit不能被抑制，必须重新抛出
            raise
        except Exception as e:
            # 大模型API错误或其他异常
            _log_error(conversation_id, str(e))
            # 保存已生成的内容
            partial_content = "".join(collected_content)
            if partial_content:
                try:
                    context_manager.add_message(conversation_id, "assistant", partial_content)
                    frappe.db.commit()  # generator中必须显式提交
                except Exception:
                    pass
            # 尝试发送error事件给前端（如果连接还在）
            error_data = json.dumps({"type": "error", "message": str(e)}, ensure_ascii=False, default=str)
            try:
                yield f"data: {error_data}\n\n".encode('utf-8')
                # 尝试发送done事件，让前端正常结束
                done_data = json.dumps({"type": "done", "conversation_id": conversation_id, "message": partial_content}, ensure_ascii=False, default=str)
                yield f"data: {done_data}\n\n".encode('utf-8')
            except Exception:
                pass

    # ========== 第3步：创建并返回Response对象 ==========
    # Frappe的handler.py第57行：if isinstance(data, Response): return data
    # 直接返回Response对象，Frappe不会进行JSON包装
    response = Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',           # 禁用缓存，确保实时传输
            'X-Accel-Buffering': 'no',             # 禁用Nginx缓冲，确保流式传输
            'Connection': 'keep-alive',            # 保持连接
            'Access-Control-Allow-Origin': '*',    # 允许跨域（如需iframe嵌入）
        }
    )
    return response


def _stream_conversation(messages, tools, conversation_id, original_message):
    """流式对话主循环（MCP服务化架构）
    
    大模型作为调度中心，自主决定：
    - 什么时候调用工具
    - 调用哪些工具
    - 什么时候结束
    
    后端只负责：
    - 转发流式输出给前端
    - 执行工具调用
    - 把工具结果返回给大模型
    - 记录完整日志
    """
    # 从配置获取最大工具调用次数
    ai_settings = get_ai_settings()
    max_tool_calls = ai_settings.get("max_tool_calls", 15)
    tool_call_count = 0
    full_response = ""
    tool_chain = []  # 记录工具调用链，用于日志分析
    has_prompted_summary = False  # 标记是否已提示大模型生成总结，防止无限循环
    
    loop_count = 0  # 调试：记录大模型调用次数
    # 获取当前用户用于debug日志
    _conv_user = frappe.session.user
    while tool_call_count < max_tool_calls:
        loop_count += 1
        # 调试日志：记录当前循环状态
        _dbg(f"=== 循环第{loop_count}次 === tool_call_count={tool_call_count}, messages数={len(messages)}")
        # 调试日志：打印最后一条消息的role和内容前80字符
        if messages:
            last_msg = messages[-1]
            last_content = str(last_msg.get("content", ""))[:80]
            _dbg(f"最后一条消息: role={last_msg['role']}, content={last_content}, has_reasoning={'reasoning_content' in last_msg}, has_tool_calls={'tool_calls' in last_msg}")

        # Debug日志：记录大模型请求
        debug_logger.log_llm_request(_conv_user, conversation_id, len(messages), len(tools), loop_count)

        # 调用大模型（流式）
        stream_result = _call_llm_stream(messages, tools)

        # 收集流式输出，同时推送给前端
        assistant_content = ""
        reasoning_content = ""  # DeepSeek思考模式的内容，必须回传给API
        tool_calls = []
        current_tool_call = None

        for event in stream_result:
            event_type = event.get("type")

            if event_type == "content":
                # 文字内容 - 直接推送给前端
                delta = event.get("delta", "")
                assistant_content += delta
                if delta:
                    yield _sse_event("content", {"content": delta})

            elif event_type == "reasoning_content":
                # 思考内容 - 不发送给前端，但必须收集以便回传给API
                reasoning_content += event.get("delta", "")

            elif event_type == "tool_call_start":
                # 开始一个工具调用
                current_tool_call = {
                    "index": event.get("index", 0),
                    "id": event.get("id", ""),
                    "name": event.get("name", ""),
                    "arguments": "",
                }
                yield _sse_event("tool_call_start", {
                    "index": current_tool_call["index"],
                    "name": current_tool_call["name"],
                })

            elif event_type == "tool_call_delta":
                # 工具调用参数增量
                if current_tool_call:
                    current_tool_call["arguments"] += event.get("delta", "")

            elif event_type == "tool_call_end":
                # 工具调用结束
                if current_tool_call:
                    try:
                        current_tool_call["arguments"] = json.loads(current_tool_call["arguments"])
                    except:
                        pass
                    tool_calls.append(current_tool_call)
                    current_tool_call = None
        
        # 调试日志：记录本次大模型返回的收集结果
        _dbg(f"循环第{loop_count}次结束: assistant_content长度={len(assistant_content)}, reasoning_content长度={len(reasoning_content)}, tool_calls数量={len(tool_calls)}")
        if assistant_content:
            _dbg(f"assistant_content前80字符: {assistant_content[:80]}")
        if tool_calls:
            _dbg(f"tool_calls: {[(tc['name'], tc.get('id','')) for tc in tool_calls]}")

        # Debug日志：记录大模型响应和AI回复内容
        debug_logger.log_llm_response(_conv_user, conversation_id,
                                      len(assistant_content), len(tool_calls), len(reasoning_content))
        debug_logger.log_assistant_reply(_conv_user, conversation_id, assistant_content,
                                         tool_calls=tool_calls if tool_calls else None,
                                         reasoning=reasoning_content if reasoning_content else None)

        # 记录助手回复到日志（增强：包含reasoning_summary和tool_name）
        _log_interaction(conversation_id, "assistant", assistant_content,
                         tool_calls=tool_calls if tool_calls else None,
                         reasoning_summary=reasoning_content if reasoning_content else None,
                         tool_name=tool_calls[0]["name"] if tool_calls else None)

        # 把助手回复加入消息历史
        assistant_msg = {"role": "assistant", "content": assistant_content}
        # DeepSeek思考模式：必须将reasoning_content回传给API，否则第二次调用会返回400错误
        if reasoning_content:
            assistant_msg["reasoning_content"] = reasoning_content
            _dbg(f"已将reasoning_content加入assistant_msg (长度={len(reasoning_content)})")
        if tool_calls:
            assistant_msg["tool_calls"] = [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    }
                }
                for tc in tool_calls
            ]
        messages.append(assistant_msg)
        
        full_response = assistant_content

        # 如果没有工具调用，说明说完了，结束
        if not tool_calls:
            _dbg(f"无tool_calls, assistant_content长度={len(assistant_content)}, tool_call_count={tool_call_count}, has_prompted_summary={has_prompted_summary}")
            # 如果大模型没有生成回复内容，但之前有工具调用，
            # 主动提示大模型基于工具结果生成总结（只提示一次，防止无限循环）
            if not assistant_content and tool_call_count > 0 and not has_prompted_summary:
                _dbg(f"触发has_prompted_summary: 主动提示大模型生成总结")
                messages.append({
                    "role": "user",
                    "content": "请基于以上工具调用的结果，给出最终的自然语言总结回复给用户。"
                })
                has_prompted_summary = True
                continue  # 再次调用大模型，让它生成回复
            _dbg(f"break退出循环, full_response长度={len(full_response)}")
            break
        
        # 有工具调用，执行工具
        tool_call_count += len(tool_calls)
        
        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc["arguments"]

            # 记录工具调用开始
            tool_start_time = time.time()

            # Debug日志：记录工具调用开始
            debug_logger.log_tool_call(_conv_user, conversation_id, tool_name, tool_args)

            # 通知前端：正在执行工具
            yield _sse_event("tool_executing", {
                "name": tool_name,
                "args": tool_args,
            })
            # Debug日志：记录SSE事件
            debug_logger.log_sse_event(_conv_user, conversation_id, "tool_executing", {"name": tool_name})

            # 执行工具
            try:
                result = tool_executor.execute_tool(tool_name, tool_args, conversation_id)

                # 计算执行时长
                tool_duration = round(time.time() - tool_start_time, 3)

                # 记录工具调用到链中
                tool_chain.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "success": result["success"],
                    "duration": tool_duration,
                })

                # 通知前端：工具执行结果
                yield _sse_event("tool_result", {
                    "name": tool_name,
                    "success": result["success"],
                    "result": result.get("result"),
                    "error": result.get("error"),
                    "duration": tool_duration,
                })
                # Debug日志：记录工具执行结果和SSE事件
                debug_logger.log_tool_result(_conv_user, conversation_id, tool_name,
                                             result["success"], result.get("result"),
                                             result.get("error"), tool_duration)
                debug_logger.log_sse_event(_conv_user, conversation_id, "tool_result",
                                          {"name": tool_name, "success": result["success"], "duration": tool_duration})

                # 记录工具执行日志（增强：写入AI Tool Execution Log）
                _log_tool_execution(conversation_id, tool_name, tool_args, result,
                                    tool_duration, interaction_id=None)

                # 构建工具结果消息（使用OpenAI标准的role=tool格式，让大模型正确理解）
                tool_result_msg = _build_tool_result_message(tool_name, result, tc.get("id", ""))
                messages.append(tool_result_msg)

            except Exception as e:
                # 工具执行出错
                tool_duration = round(time.time() - tool_start_time, 3)

                tool_chain.append({
                    "tool": tool_name,
                    "args": tool_args,
                    "success": False,
                    "error": str(e),
                    "duration": tool_duration,
                })

                yield _sse_event("tool_result", {
                    "name": tool_name,
                    "success": False,
                    "result": None,
                    "error": str(e),
                    "duration": tool_duration,
                })
                # Debug日志：记录工具执行失败
                debug_logger.log_tool_result(_conv_user, conversation_id, tool_name,
                                             False, None, str(e), tool_duration)
                debug_logger.log_error(_conv_user, conversation_id, str(e),
                                       context={"tool": tool_name, "args": tool_args, "phase": "tool_execution"})

                # 记录工具执行失败日志（增强：写入AI Tool Execution Log + AI Error Log）
                _log_tool_execution(conversation_id, tool_name, tool_args, None,
                                    tool_duration, error=e)
                _log_error(conversation_id, str(e), tool_name=tool_name,
                           severity="error",
                           context={"args": tool_args, "phase": "tool_execution"})

                # 构建错误结果消息（使用role=tool格式，携带tool_call_id）
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": f"【工具执行结果 - {tool_name}】\n状态: ❌ 失败\n错误信息: {str(e)}\n\n请分析错误原因，尝试用其他方式或其他工具完成任务。如果无法解决，请告诉我具体需要什么信息。",
                })
    
    # 保存最终回复
    # 关键修复：generator中数据库操作不会自动提交，必须显式commit
    # 否则assistant消息不会持久化，导致下一轮对话丢失上下文（AI重复查询）
    # 同时保存tool_chain信息，让下一轮对话AI能知道之前调用了什么工具
    if full_response:
        # 将tool_chain转换为简洁的工具调用记录，用于历史上下文
        tool_calls_summary = [
            {"name": tc["tool"], "success": tc["success"]}
            for tc in tool_chain
        ] if tool_chain else None
        context_manager.add_message(conversation_id, "assistant", full_response,
                                     tool_calls=tool_calls_summary)
        frappe.db.commit()

    # 记录完整的任务摘要日志
    _log_task_summary(conversation_id, original_message, full_response, tool_chain, tool_call_count)
    frappe.db.commit()

    # 更新账号级长上下文记忆（轻量：统计数据+对话记录追加）
    # 让下次对话时大模型能"记住"本次交互
    try:
        memory_manager.update_conversation_stats(
            frappe.session.user, conversation_id,
            message_count=len(history) + 2,  # 历史消息 + 用户当前消息 + 助手回复
            tool_call_count=tool_call_count,
        )
    except Exception:
        pass

    # 通知前端：完成
    yield _sse_event("done", {
        "conversation_id": conversation_id,
        "message": full_response,
        "tool_call_count": tool_call_count,
        "tool_chain": tool_chain,
    })
    # Debug日志：记录对话结束（含最终AI回复完整内容）
    debug_logger.log_system(_conv_user, conversation_id,
                           f"对话结束，工具调用{tool_call_count}次，最终回复长度{len(full_response)}")
    debug_logger.log_assistant_reply(_conv_user, conversation_id, full_response,
                                     tool_calls=None, reasoning=None)


def _sanitize_null_values(data):
    """递归将数据中的None值替换为友好描述，避免大模型把null描述为"undefined"

    递归处理dict和list，把None替换为"无"，把空字符串替换为"未提供"。
    其他类型保持不变。

    Args:
        data: 任意Python对象

    Returns:
        处理后的对象（不修改原对象）
    """
    if data is None:
        return "无"
    if isinstance(data, str):
        return data if data else "未提供"
    if isinstance(data, dict):
        return {k: _sanitize_null_values(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_sanitize_null_values(item) for item in data]
    return data


def _build_tool_result_message(tool_name, result, tool_call_id=""):
    """构建工具结果消息（使用OpenAI/DeepSeek标准的role=tool格式）

    使用标准的{"role": "tool", "tool_call_id": ..., "content": ...}格式，
    让大模型能正确识别这是工具调用结果，并基于此生成回复。

    包含：
    - 工具名称
    - 执行状态
    - 结果摘要
    - 完整结果数据
    """
    success = result["success"]
    status_icon = "✅" if success else "❌"
    status_text = "成功" if success else "失败"

    if success:
        result_data = result.get("result", {})
        # 构建结果摘要
        summary = _build_result_summary(tool_name, result_data)

        # 将None值替换为友好描述，避免大模型把null描述为"undefined"
        safe_data = _sanitize_null_values(result_data)

        content = f"""【工具执行结果 - {tool_name}】
状态: {status_icon} {status_text}

📋 结果摘要:
{summary}

📦 完整数据:
```json
{json.dumps(safe_data, ensure_ascii=False, indent=2, default=str)}
```

请基于以上结果继续处理。如果还需要调用其他工具，请继续。如果任务已经完成，请给出最终的自然语言总结。
注意：数据中的"无"或"未提供"表示该字段没有值，不要使用"undefined"描述。"""
    else:
        error_msg = result.get("error", "未知错误")
        content = f"""【工具执行结果 - {tool_name}】
状态: {status_icon} {status_text}

❌ 错误信息: {error_msg}

请分析错误原因，尝试用其他方式或其他工具完成任务。如果无法解决，请告诉我具体需要什么信息。"""

    # 使用OpenAI标准的role=tool格式，携带tool_call_id
    return {"role": "tool", "tool_call_id": tool_call_id, "content": content}


def _build_result_summary(tool_name, result_data):
    """构建工具结果的自然语言摘要
    
    针对不同工具，提取关键信息生成摘要，
    帮助大模型快速理解结果。
    """
    if not isinstance(result_data, dict):
        return str(result_data)
    
    # 查询类工具摘要
    if tool_name in ["search_customer", "search_supplier", "search_item", "search_account"]:
        count = result_data.get("count", 0)
        items = result_data.get("customers") or result_data.get("suppliers") or result_data.get("items") or result_data.get("accounts") or []
        if count == 0:
            return "未找到匹配的结果"
        names = [item.get("customer_name") or item.get("supplier_name") or 
                 item.get("item_name") or item.get("account_name") or item.get("name", "") 
                 for item in items[:3]]
        return f"找到 {count} 条结果，前3个：{', '.join(names)}"
    
    # 库存查询类
    elif tool_name in ["get_item_stock", "get_warehouse_stock", "get_all_stock_summary"]:
        total = result_data.get("total_qty") or result_data.get("count", 0)
        warehouses = result_data.get("warehouses") or result_data.get("stock") or result_data.get("summary", [])
        if isinstance(total, (int, float)):
            return f"总库存数量: {total}，分布在 {len(warehouses)} 个仓库"
        return f"共 {len(warehouses)} 条库存记录"
    
    # 创建类工具摘要
    elif tool_name.startswith("create_"):
        docname = result_data.get("docname", "")
        doctype = result_data.get("doctype", tool_name.replace("create_", ""))
        name = result_data.get("customer_name") or result_data.get("supplier_name") or \
               result_data.get("item_name") or result_data.get("warehouse_name") or \
               result_data.get("account_name") or docname
        return f"成功创建【{name}】，编号: {docname}"
    
    # 提交类工具
    elif tool_name.startswith("submit_"):
        docname = result_data.get("docname", "")
        status = result_data.get("status", "")
        return f"单据 {docname} 已提交，当前状态: {status}"
    
    # 详情查询类
    elif tool_name.startswith("get_") and tool_name.endswith("_details"):
        name = result_data.get("customer_name") or result_data.get("supplier_name") or \
               result_data.get("item_name") or ""
        return f"已获取 {name} 的详细信息"
    
    # 快速销售
    elif tool_name == "quick_sale":
        summary = result_data.get("summary", {})
        customer = summary.get("customer", "")
        total = summary.get("total_amount", 0)
        so = summary.get("sales_order", "")
        si = summary.get("sales_invoice", "")
        pe = summary.get("payment_entry", "")
        return f"为客户【{customer}】完成快速销售，金额 {total} 元\n- 销售订单: {so}\n- 销售发票: {si}\n- 收款凭证: {pe}"
    
    # 列表类工具
    elif tool_name.startswith("list_"):
        count = result_data.get("count", 0)
        return f"共找到 {count} 条记录"
    
    # 默认摘要
    else:
        keys = list(result_data.keys())[:5]
        return f"返回字段: {', '.join(keys)}"


def _call_llm_stream(messages, tools):
    """调用大模型（流式）
    
    返回生成器，产生事件：
    - {"type": "content", "delta": "xxx"}
    - {"type": "tool_call_start", "index": 0, "id": "xxx", "name": "xxx"}
    - {"type": "tool_call_delta", "index": 0, "delta": "xxx"}
    - {"type": "tool_call_end", "index": 0}
    """
    config = llm_service.get_llm_config()
    
    if not config["api_key"]:
        yield {"type": "content", "delta": "请先在AI ERP Settings中配置LLM API Key"}
        return
    
    # 规范化消息
    normalized_messages = _normalize_messages(messages)
    
    payload = {
        "model": config["model"],
        "messages": normalized_messages,
        "stream": True,
        "temperature": 0.7,
    }
    
    # 添加工具定义
    if tools:
        payload["tools"] = [
            {"type": "function", "function": tool}
            for tool in tools
        ]
    
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    
    import requests
    
    try:
        # timeout设为None，表示永久等待，不限制大模型处理时间
        # 大模型处理复杂任务可能需要十几分钟，不能用等待时长的方式判断结束
        # 结束条件由大模型返回的done事件或连接断开异常决定
        response = requests.post(
            f"{config['api_url']}/chat/completions",
            headers=headers,
            json=payload,
            stream=True,
            timeout=None,  # 无超时限制，以大模型返回结果为准
        )

        # 检查HTTP状态码，流式模式下requests不会自动抛出HTTP错误
        if response.status_code != 200:
            error_text = response.text[:500] if response.text else "无错误信息"
            _dbg(f"HTTP错误: status={response.status_code}, error={error_text[:200]}")
            yield {"type": "content", "delta": f"\n\n[请求出错: HTTP {response.status_code}: {error_text}]"}
            return

        _dbg(f"HTTP 200成功, 开始读取流式响应...")
        tool_calls_buffer = {}  # 缓存正在构建的tool_call
        line_count = 0
        
        for line in response.iter_lines():
            if not line:
                continue

            line = line.decode('utf-8') if isinstance(line, bytes) else line
            line_count += 1
            
            if line.startswith("data: "):
                data_str = line[6:]
                if data_str == "[DONE]":
                    break
                
                try:
                    data = json.loads(data_str)
                except json.JSONDecodeError:
                    continue

                # 防御：choices数组可能为空，避免IndexError
                choices = data.get("choices", [])
                if not choices:
                    continue
                delta = choices[0].get("delta", {})

                # 处理内容增量
                if "content" in delta and delta["content"]:
                    yield {"type": "content", "delta": delta["content"]}

                # 处理思考内容（DeepSeek思考模式，必须保存以便回传给API）
                if "reasoning_content" in delta and delta["reasoning_content"]:
                    yield {"type": "reasoning_content", "delta": delta["reasoning_content"]}

                # 处理工具调用
                if "tool_calls" in delta:
                    for tc_delta in delta["tool_calls"]:
                        index = tc_delta.get("index", 0)
                        
                        if index not in tool_calls_buffer:
                            # 新的工具调用开始
                            tool_calls_buffer[index] = {
                                "id": tc_delta.get("id", ""),
                                "name": "",
                                "arguments": "",
                                "started": False,
                            }
                        
                        buf = tool_calls_buffer[index]
                        
                        # 检查是否有function信息
                        if "function" in tc_delta:
                            func = tc_delta["function"]
                            if "name" in func and func["name"]:
                                buf["name"] += func["name"]
                                if not buf["started"]:
                                    buf["started"] = True
                                    yield {
                                        "type": "tool_call_start",
                                        "index": index,
                                        "id": buf["id"],
                                        "name": buf["name"],
                                    }
                            
                            if "arguments" in func and func["arguments"]:
                                buf["arguments"] += func["arguments"]
                                yield {
                                    "type": "tool_call_delta",
                                    "index": index,
                                    "delta": func["arguments"],
                                }
        
        # 所有工具调用结束（在try块内）
        _dbg(f"流式响应读取完毕, 共{line_count}行, tool_calls_buffer={list(tool_calls_buffer.keys())}")
        for index in sorted(tool_calls_buffer.keys()):
            yield {"type": "tool_call_end", "index": index}

    except Exception as e:
        _dbg(f"_call_llm_stream异常: {str(e)}")
        yield {"type": "content", "delta": f"\n\n[请求出错: {str(e)}]"}


def _normalize_messages(messages):
    """规范化消息格式

    确保消息符合OpenAI/DeepSeek API规范：
    - role=tool的消息必须携带tool_call_id
    - role=assistant的消息如果有tool_calls，content可以为空字符串
    """
    normalized = []
    for msg in messages:
        content = msg.get("content", "")
        if content is None:
            content = ""

        entry = {
            "role": msg["role"],
            "content": content,
        }

        # 如果有tool_calls，带上
        if msg.get("tool_calls"):
            entry["tool_calls"] = msg["tool_calls"]

        # DeepSeek思考模式：reasoning_content必须回传给API
        if msg.get("reasoning_content"):
            entry["reasoning_content"] = msg["reasoning_content"]

        # role=tool的消息必须携带tool_call_id
        if msg["role"] == "tool" and msg.get("tool_call_id"):
            entry["tool_call_id"] = msg["tool_call_id"]

        normalized.append(entry)

    return normalized


def _sse_event(event_type, data):
    """生成SSE事件

    使用default=str统一处理date/datetime等非JSON原生类型，
    避免工具结果中包含日期字段时JSON序列化失败。
    """
    event_data = json.dumps({"type": event_type, **data}, ensure_ascii=False, default=str)
    return f"data: {event_data}\n\n"


# ==================== 日志记录功能 ====================

def _log_interaction(conversation_id, role, content, tool_calls=None,
                     reasoning_summary=None, tool_name=None, error_category=None):
    """记录交互消息到日志（增强版）

    增强字段：
    - user: 当前用户，便于按账号分析
    - reasoning_summary: 大模型思考过程摘要（DeepSeek reasoning_content）
    - tool_name: 涉及的工具名，便于按工具统计
    - error_category: 错误分类，用于3天周期分析报告

    用于后续分析：
    - 用户的问题类型分布
    - 助手的回答质量
    - 工具调用的准确性
    - 思考过程的合理性
    """
    try:
        ai_settings = get_ai_settings()
        if not ai_settings.get("enable_interaction_log", True):
            return

        # 推断错误分类（根据内容关键词）
        if error_category is None and content:
            error_category = _classify_error(content)

        log = frappe.get_doc({
            "doctype": "AI Interaction Log",
            "interaction_id": str(uuid.uuid4()),
            "conversation": conversation_id,
            "user": frappe.session.user,
            "role": role,
            "content": content[:10000] if content else "",
            "tool_calls": json.dumps(tool_calls, ensure_ascii=False, default=str) if tool_calls else None,
            "reasoning_summary": (reasoning_summary[:2000] if reasoning_summary else None),
            "tool_name": tool_name or (tool_calls[0]["name"] if tool_calls else None),
            "error_category": error_category or "none",
            "timestamp": frappe.utils.now(),
        })
        log.insert(ignore_permissions=True)
        return log.name
    except Exception:
        return None


def _classify_error(text):
    """根据错误文本关键词推断错误分类

    用于自动给错误日志打标签，便于3天周期聚合分析。
    """
    if not text:
        return None
    text_lower = text.lower()
    if "unknown column" in text_lower or "sql" in text_lower:
        return "sql_error"
    if "is not json serializable" in text_lower or "serialization" in text_lower:
        return "serialization"
    if "permission" in text_lower or "not permitted" in text_lower:
        return "permission"
    if "timeout" in text_lower or "timed out" in text_lower:
        return "timeout"
    if "csrf" in text_lower or "400" in text_lower:
        return "llm_error"
    if "unknown column" in text_lower or "field" in text_lower:
        return "field_error"
    if "connection" in text_lower or "refused" in text_lower:
        return "connection"
    return "other"


def _log_tool_execution(conversation_id, tool_name, tool_args, result,
                        duration_sec, interaction_id=None, error=None):
    """记录工具执行日志到 AI Tool Execution Log

    每次工具调用（无论成功失败）都写入一条记录，
    作为3天周期自动优化机制的核心数据源。

    Args:
        conversation_id: 对话ID
        tool_name: 工具函数名
        tool_args: 调用参数（dict）
        result: 工具返回结果（dict，含success字段）
        duration_sec: 执行耗时（秒）
        interaction_id: 关联的交互日志ID
        error: 异常对象（执行抛异常时）
    """
    try:
        success = result["success"] if result else False
        error_msg = error or result.get("error") if result else str(error)
        # 推断错误分类
        error_category = "none" if success else _classify_error(str(error_msg or ""))

        # 推断服务类别
        service_category = _infer_service_category(tool_name)

        log = frappe.get_doc({
            "doctype": "AI Tool Execution Log",
            "log_id": str(uuid.uuid4()),
            "conversation": conversation_id,
            "interaction": interaction_id,
            "user": frappe.session.user,
            "tool_name": tool_name,
            "service_category": service_category,
            "arguments": json.dumps(tool_args, ensure_ascii=False, default=str) if tool_args else None,
            "result": json.dumps(result.get("result") if result else None,
                                 ensure_ascii=False, default=str) if success else None,
            "success": 1 if success else 0,
            "error_message": (str(error_msg)[:2000] if error_msg and not success else None),
            "error_category": error_category,
            "duration_ms": int(duration_sec * 1000),
            "timestamp": frappe.utils.now(),
        })
        log.insert(ignore_permissions=True)
    except Exception:
        pass


def _infer_service_category(tool_name):
    """根据工具名推断所属服务类别

    用于按业务域聚合统计工具调用情况。
    """
    if not tool_name:
        return "other"
    # 按关键词匹配服务域
    category_map = [
        ("item", ["item"]),
        ("stock", ["stock", "warehouse"]),
        ("customer", ["customer"]),
        ("supplier", ["supplier"]),
        ("sales_order", ["sales_order", "delivery_note", "sales_process"]),
        ("purchase_order", ["purchase_order", "purchase_receipt"]),
        ("accounting", ["account", "journal", "payment", "invoice"]),
        ("bank", ["bank"]),
        ("expense", ["expense"]),
    ]
    name_lower = tool_name.lower()
    for category, keywords in category_map:
        if any(kw in name_lower for kw in keywords):
            return category
    return "other"


def _log_task_summary(conversation_id, user_message, assistant_response, tool_chain, tool_call_count):
    """记录任务摘要日志
    
    用于分析：
    - 任务完成率
    - 工具调用链的合理性
    - 哪些任务需要更多工具调用
    - 提示词优化方向
    """
    try:
        ai_settings = get_ai_settings()
        if not ai_settings.get("enable_task_summary_log", True):
            return
        
        summary = frappe.get_doc({
            "doctype": "AI Task Summary",
            "task_id": str(uuid.uuid4()),
            "conversation": conversation_id,
            "user_message": user_message[:500] if user_message else "",
            "assistant_response": assistant_response[:2000] if assistant_response else "",
            "tool_call_count": tool_call_count,
            "tool_chain": json.dumps(tool_chain, ensure_ascii=False) if tool_chain else None,
            "completed_at": frappe.utils.now(),
            "status": "Completed" if assistant_response else "Failed",
        })
        summary.insert(ignore_permissions=True)
    except Exception:
        pass


def _log_error(conversation_id, error_message, tool_name=None, severity=None, context=None):
    """记录错误日志（增强版）

    增强字段：
    - user: 出错时的用户
    - error_category: 自动推断的错误分类
    - tool_name: 出错时调用的工具（如适用）
    - severity: 错误严重级别（info/warning/error/critical）
    - context: 出错上下文（JSON，消息片段/参数等）
    """
    try:
        ai_settings = get_ai_settings()
        if not ai_settings.get("enable_error_log", True):
            return

        import traceback
        error_text = str(error_message) if error_message else ""
        # 自动推断错误分类
        error_category = _classify_error(error_text) or "other"
        # 推断严重级别
        if severity is None:
            severity = _infer_severity(error_text, error_category)

        error_log = frappe.get_doc({
            "doctype": "AI Error Log",
            "error_id": str(uuid.uuid4()),
            "conversation": conversation_id,
            "user": frappe.session.user,
            "error_message": error_text[:2000],
            "error_type": type(error_message).__name__ if error_message else "Error",
            "error_category": error_category,
            "tool_name": tool_name,
            "severity": severity,
            "stack_trace": traceback.format_exc()[:5000],
            "context": json.dumps(context, ensure_ascii=False, default=str) if context else None,
            "timestamp": frappe.utils.now(),
        })
        error_log.insert(ignore_permissions=True)
    except Exception:
        pass


def _infer_severity(error_text, error_category):
    """根据错误文本和分类推断严重级别

    critical: 系统不可用/数据库连接失败
    error:    业务逻辑错误/工具执行失败
    warning:  可恢复的异常/降级行为
    info:     信息性记录
    """
    if not error_text:
        return "error"
    text_lower = error_text.lower()
    # critical: 影响系统可用性
    if any(kw in text_lower for kw in ["database", "connection refused", "out of memory"]):
        return "critical"
    # critical: 数据库结构性错误
    if error_category in ("sql_error", "connection") and "unknown column" not in text_lower:
        return "critical"
    # warning: 序列化/字段错误通常是可修复的
    if error_category in ("serialization", "field_error"):
        return "warning"
    # warning: 权限问题
    if error_category == "permission":
        return "warning"
    # error: LLM错误/工具执行错误/超时
    return "error"


# ==================== 兼容旧版的非流式接口 ====================

@frappe.whitelist(allow_guest=True)
def send_message(message, conversation_id=None):
    """普通聊天接口（非流式，兼容旧版）"""
    if not conversation_id:
        conversation_id = context_manager.create_conversation()
    
    context_manager.add_message(conversation_id, "user", message)
    history = context_manager.get_history(conversation_id, limit=100)
    tools = tool_registry.get_all_tools()
    
    messages = [
        {"role": "system", "content": get_system_prompt()},
        *history,
        {"role": "user", "content": message},
    ]
    
    # 非流式调用
    result = _run_conversation_non_stream(messages, tools, conversation_id)
    
    context_manager.add_message(conversation_id, "assistant", result["message"])
    
    return {
        "conversation_id": conversation_id,
        "message": result["message"],
        "need_confirmation": False,
        "tool_calls": result.get("tool_calls", 0),
    }


def _run_conversation_non_stream(messages, tools, conversation_id, max_iterations=15):
    """非流式对话（用于兼容）"""
    full_message = ""
    tool_call_count = 0
    
    while tool_call_count < max_iterations:
        try:
            response = llm_service.call_llm(messages, tools=tools)
        except Exception as e:
            return {"message": f"抱歉，AI服务暂时不可用：{str(e)}", "tool_calls": tool_call_count}
        
        content = response.get("content", "") or ""
        tool_calls = response.get("tool_calls", [])
        
        full_message += content
        
        if not tool_calls:
            break
        
        tool_call_count += len(tool_calls)
        
        # 添加助手消息
        messages.append({
            "role": "assistant",
            "content": content,
            "tool_calls": [
                {
                    "id": tc.get("id", ""),
                    "type": "function",
                    "function": {
                        "name": tc["name"],
                        "arguments": json.dumps(tc["arguments"], ensure_ascii=False),
                    }
                }
                for tc in tool_calls
            ]
        })
        
        # 执行工具
        for tc in tool_calls:
            tool_name = tc["name"]
            tool_args = tc["arguments"]
            
            try:
                result = tool_executor.execute_tool(tool_name, tool_args, conversation_id)
                tool_result_msg = _build_tool_result_message(tool_name, result)
                messages.append(tool_result_msg)
            except Exception as e:
                messages.append({
                    "role": "user",
                    "content": f"【工具执行结果 - {tool_name}】\n状态: ❌ 失败\n错误信息: {str(e)}\n\n请分析错误原因，尝试用其他方式或其他工具完成任务。",
                })
    
    return {"message": full_message or "好的，我明白了。", "tool_calls": tool_call_count}


# ==================== 对话管理接口 ====================

@frappe.whitelist(allow_guest=True)
def new_conversation():
    """创建新对话"""
    conversation_id = context_manager.create_conversation()
    return {"conversation_id": conversation_id}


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
def get_history(conversation_id, limit=100):
    """获取对话历史"""
    messages = context_manager.get_history(conversation_id, limit=limit)
    return {"conversation_id": conversation_id, "messages": messages}
