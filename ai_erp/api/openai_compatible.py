"""OpenAI兼容API - 为Open WebUI提供标准的OpenAI接口

支持功能：
- /v1/models - 列出可用模型
- /v1/chat/completions - 聊天补全（支持流式和非流式，支持Function Calling）
- /v1/erp/tools - 获取ERP工具列表

ERP工具会自动注入到对话中，大模型可以通过Function Calling调用ERP系统的各种功能。
"""

import json
import time
import frappe
from frappe import _
from ai_erp.ai import llm_service
from ai_erp.ai import tool_executor
from ai_erp.ai.prompt_templates import get_system_prompt, is_tool_enabled
from ai_erp.ai import tool_registry
from ai_erp.ai import context_manager

# 导入工具模块以触发注册
from ai_erp.tools import item_tools, customer_tools, stock_tools, sales_order_tools
from ai_erp.tools import purchase_order_tools, stock_entry_tools, accounting_tools
from ai_erp.tools import customer_management_tools, supplier_tools, bank_account_tools
from ai_erp.tools import account_management_tools, expense_tools, item_management_tools
from ai_erp.tools import warehouse_tools, sales_process_tools


@frappe.whitelist(allow_guest=True)
def list_models():
    """获取可用模型列表（OpenAI兼容格式）
    
    Returns:
        dict: 模型列表
    """
    config = llm_service.get_llm_config()
    model = config.get("model", "deepseek-chat")
    
    result = {
        "object": "list",
        "data": [
            {
                "id": model,
                "object": "model",
                "created": int(time.time()),
                "owned_by": "erp-system",
            }
        ]
    }
    
    # 使用download类型返回原始JSON，避免Frappe的message包装
    frappe.response["type"] = "download"
    frappe.response["content_type"] = "application/json"
    frappe.response["filename"] = "models.json"
    frappe.response["display_content_as"] = "inline"
    frappe.response["filecontent"] = json.dumps(result, ensure_ascii=False)
    
    return


@frappe.whitelist(allow_guest=True)
def chat_completions():
    """聊天补全接口（OpenAI兼容格式）
    
    支持：
    - 流式输出（stream=true）
    - Function Calling（tools参数）
    - 自动注入ERP工具
    
    请求体格式与OpenAI /v1/chat/completions一致
    """
    # 获取请求数据
    try:
        data = json.loads(frappe.local.form_dict.get("data", "{}")) if frappe.local.form_dict.get("data") else {}
    except json.JSONDecodeError:
        data = {}
    
    # 如果data为空，尝试直接从request body获取
    if not data and hasattr(frappe.local, 'request') and frappe.local.request:
        try:
            body = frappe.local.request.get_data(as_text=True)
            if body:
                data = json.loads(body)
        except Exception:
            pass
    
    messages = data.get("messages", [])
    stream = data.get("stream", False)
    model = data.get("model", "")
    
    # 获取ERP工具（按服务开关过滤）
    all_tools = tool_registry.get_all_tools()
    erp_tools = [t for t in all_tools if is_tool_enabled(t["name"])]
    
    # 合并请求中的tools和ERP工具
    request_tools = data.get("tools", [])
    all_tools_combined = list(request_tools)
    
    # 添加ERP工具（转换为OpenAI格式）
    for tool in erp_tools:
        all_tools_combined.append({
            "type": "function",
            "function": {
                "name": tool["name"],
                "description": tool["description"],
                "parameters": tool["parameters"],
            }
        })
    
    # 如果没有消息，返回错误
    if not messages:
        frappe.response["type"] = "json"
        return {"error": "messages is required"}
    
    # 创建对话（用于日志记录）
    conversation_id = context_manager.create_conversation()
    
    # 记录用户消息
    last_user_msg = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            last_user_msg = msg.get("content", "")
            break
    
    # 构建带系统提示词的消息列表
    system_prompt = get_system_prompt()
    full_messages = [{"role": "system", "content": system_prompt}] + messages
    
    if stream:
        return _stream_chat_completions(full_messages, all_tools_combined, model, conversation_id)
    else:
        result = _non_stream_chat_completions(full_messages, all_tools_combined, model, conversation_id)
        # 使用download类型返回原始JSON
        frappe.response["type"] = "download"
        frappe.response["content_type"] = "application/json"
        frappe.response["filename"] = "completion.json"
        frappe.response["display_content_as"] = "inline"
        frappe.response["filecontent"] = json.dumps(result, ensure_ascii=False)
        return


def _non_stream_chat_completions(messages, tools, model, conversation_id):
    """非流式聊天补全
    
    Args:
        messages: 消息列表
        tools: 工具列表
        model: 模型名称
        conversation_id: 对话ID
        
    Returns:
        dict: OpenAI格式的响应
    """
    max_iterations = 5
    current_messages = list(messages)
    
    for iteration in range(max_iterations):
        # 调用LLM
        response = _call_llm_non_stream(current_messages, tools, model)
        
        # 检查是否有工具调用
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {})
        tool_calls = message.get("tool_calls", [])
        
        if not tool_calls:
            # 没有工具调用，直接返回
            return _build_non_stream_response(message, conversation_id)
        
        # 有工具调用，执行工具
        tool_results = []
        for tc in tool_calls:
            func = tc.get("function", {})
            tool_name = func.get("name", "")
            tool_args_str = func.get("arguments", "{}")
            
            try:
                tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
            except json.JSONDecodeError:
                tool_args = {}
            
            # 执行工具
            result = tool_executor.execute_tool(tool_name, tool_args, conversation_id)
            
            tool_results.append({
                "tool_call_id": tc.get("id", ""),
                "role": "tool",
                "name": tool_name,
                "content": json.dumps(result.get("result") if result.get("success") else {"error": result.get("error")}, ensure_ascii=False),
            })
        
        # 将助手消息和工具结果添加到消息列表
        current_messages.append(message)
        current_messages.extend(tool_results)
    
    # 达到最大迭代次数，返回最后一条消息
    return _build_non_stream_response({"role": "assistant", "content": "抱歉，处理步骤过多，请简化您的请求。"}, conversation_id)


def _call_llm_non_stream(messages, tools, model):
    """调用LLM（非流式）
    
    Args:
        messages: 消息列表
        tools: 工具列表
        model: 模型名称
        
    Returns:
        dict: LLM响应
    """
    config = llm_service.get_llm_config()
    
    if not config["api_key"]:
        return {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": "请先在AI ERP Settings中配置LLM API Key"
                }
            }]
        }
    
    # 规范化消息
    normalized_messages = _normalize_messages(messages)
    
    payload = {
        "model": model or config["model"],
        "messages": normalized_messages,
        "temperature": 0.7,
    }
    
    # 添加工具定义
    if tools:
        payload["tools"] = tools
    
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    
    import requests
    
    try:
        response = requests.post(
            f"{config['api_url']}/chat/completions",
            headers=headers,
            json=payload,
            timeout=120,
        )
        response.raise_for_status()
        return response.json()
    except Exception as e:
        return {
            "choices": [{
                "message": {
                    "role": "assistant",
                    "content": f"请求出错: {str(e)}"
                }
            }]
        }


def _normalize_messages(messages):
    """规范化消息格式
    
    Args:
        messages: 原始消息列表
        
    Returns:
        list: 规范化后的消息列表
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
        
        # 如果是tool角色的消息，带上tool_call_id
        if msg.get("role") == "tool" and msg.get("tool_call_id"):
            entry["tool_call_id"] = msg["tool_call_id"]
            entry["role"] = "tool"
        
        normalized.append(entry)
    
    return normalized


def _build_non_stream_response(message, conversation_id):
    """构建非流式响应
    
    Args:
        message: 助手消息
        conversation_id: 对话ID
        
    Returns:
        dict: OpenAI格式的响应
    """
    return {
        "id": f"chatcmpl-{conversation_id}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": message.get("model", "deepseek-chat"),
        "choices": [{
            "index": 0,
            "message": message,
            "finish_reason": message.get("finish_reason", "stop"),
        }],
        "usage": {
            "prompt_tokens": 0,
            "completion_tokens": 0,
            "total_tokens": 0,
        }
    }


def _stream_chat_completions(messages, tools, model, conversation_id):
    """流式聊天补全
    
    Args:
        messages: 消息列表
        tools: 工具列表
        model: 模型名称
        conversation_id: 对话ID
        
    Returns:
        流式响应
    """
    result_chunks = []
    max_iterations = 5
    current_messages = list(messages)
    
    for iteration in range(max_iterations):
        # 调用LLM流式
        tool_calls_buffer = {}
        has_content = False
        has_tool_calls = False
        
        config = llm_service.get_llm_config()
        
        if not config["api_key"]:
            result_chunks.append(_build_stream_chunk("content", "请先在AI ERP Settings中配置LLM API Key"))
            result_chunks.append(_build_stream_done())
            break
        
        normalized_messages = _normalize_messages(current_messages)
        
        payload = {
            "model": model or config["model"],
            "messages": normalized_messages,
            "stream": True,
            "temperature": 0.7,
        }
        
        if tools:
            payload["tools"] = tools
        
        headers = {
            "Authorization": f"Bearer {config['api_key']}",
            "Content-Type": "application/json",
        }
        
        import requests
        
        try:
            response = requests.post(
                f"{config['api_url']}/chat/completions",
                headers=headers,
                json=payload,
                stream=True,
                timeout=180,
            )
            
            assistant_msg = {"role": "assistant", "content": "", "tool_calls": []}
            current_tool_calls = {}
            
            for line in response.iter_lines():
                if not line:
                    continue
                
                line = line.decode('utf-8') if isinstance(line, bytes) else line
                
                if line.startswith("data: "):
                    data_str = line[6:]
                    if data_str == "[DONE]":
                        break
                    
                    try:
                        data = json.loads(data_str)
                    except json.JSONDecodeError:
                        continue
                    
                    delta = data.get("choices", [{}])[0].get("delta", {})
                    
                    # 内容增量
                    if "content" in delta and delta["content"]:
                        has_content = True
                        assistant_msg["content"] += delta["content"]
                        result_chunks.append(_build_stream_content_chunk(delta["content"]))
                    
                    # 工具调用增量
                    if "tool_calls" in delta:
                        has_tool_calls = True
                        for tc_delta in delta["tool_calls"]:
                            index = tc_delta.get("index", 0)
                            
                            if index not in current_tool_calls:
                                current_tool_calls[index] = {
                                    "id": tc_delta.get("id", ""),
                                    "type": "function",
                                    "function": {
                                        "name": "",
                                        "arguments": "",
                                    }
                                }
                            
                            tc_buf = current_tool_calls[index]
                            
                            if "function" in tc_delta:
                                func = tc_delta["function"]
                                if "name" in func and func["name"]:
                                    tc_buf["function"]["name"] += func["name"]
                                if "arguments" in func and func["arguments"]:
                                    tc_buf["function"]["arguments"] += func["arguments"]
            
            # 构建完整的tool_calls列表
            if current_tool_calls:
                tool_calls_list = []
                for index in sorted(current_tool_calls.keys()):
                    tool_calls_list.append(current_tool_calls[index])
                assistant_msg["tool_calls"] = tool_calls_list
            
            if not has_tool_calls:
                # 没有工具调用，结束流式
                result_chunks.append(_build_stream_done())
                break
            
            # 有工具调用，执行工具
            tool_results = []
            for tc in assistant_msg.get("tool_calls", []):
                func = tc.get("function", {})
                tool_name = func.get("name", "")
                tool_args_str = func.get("arguments", "{}")
                
                try:
                    tool_args = json.loads(tool_args_str) if isinstance(tool_args_str, str) else tool_args_str
                except json.JSONDecodeError:
                    tool_args = {}
                
                # 通知前端工具执行中
                result_chunks.append(_build_stream_tool_call_chunk(tc))
                
                # 执行工具
                result = tool_executor.execute_tool(tool_name, tool_args, conversation_id)
                
                result_content = json.dumps(
                    result.get("result") if result.get("success") else {"error": result.get("error")},
                    ensure_ascii=False
                )
                
                tool_results.append({
                    "tool_call_id": tc.get("id", ""),
                    "role": "tool",
                    "name": tool_name,
                    "content": result_content,
                })
                
                # 通知前端工具结果
                result_chunks.append(_build_stream_tool_result_chunk(tc.get("id", ""), tool_name, result_content))
            
            # 将助手消息和工具结果添加到消息列表
            current_messages.append(assistant_msg)
            current_messages.extend(tool_results)
            
        except Exception as e:
            result_chunks.append(_build_stream_content_chunk(f"\n\n请求出错: {str(e)}"))
            result_chunks.append(_build_stream_done())
            break
    
    # 使用Frappe的download类型返回原始内容
    full_response = "".join(result_chunks)
    frappe.response["type"] = "download"
    frappe.response["content_type"] = "text/event-stream"
    frappe.response["filename"] = "stream.txt"
    frappe.response["display_content_as"] = "inline"
    frappe.response["filecontent"] = full_response
    
    return


def _build_stream_content_chunk(content):
    """构建内容流式数据块
    
    Args:
        content: 内容增量
        
    Returns:
        str: SSE格式数据
    """
    data = {
        "id": "chatcmpl-" + str(int(time.time() * 1000)),
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": "deepseek-chat",
        "choices": [{
            "index": 0,
            "delta": {
                "content": content,
            },
            "finish_reason": None,
        }]
    }
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _build_stream_tool_call_chunk(tool_call):
    """构建工具调用流式数据块
    
    Args:
        tool_call: 工具调用信息
        
    Returns:
        str: SSE格式数据
    """
    data = {
        "id": "chatcmpl-" + str(int(time.time() * 1000)),
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": "deepseek-chat",
        "choices": [{
            "index": 0,
            "delta": {
                "tool_calls": [tool_call],
            },
            "finish_reason": None,
        }]
    }
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def _build_stream_tool_result_chunk(tool_call_id, tool_name, content):
    """构建工具结果流式数据块（注意：工具结果通常不在流式输出中，这里用特殊格式）
    
    Args:
        tool_call_id: 工具调用ID
        tool_name: 工具名称
        content: 结果内容
        
    Returns:
        str: SSE格式数据
    """
    # 工具结果不在标准的chat.completion.chunk中，这里用自定义事件
    # Open WebUI会自动处理工具调用和结果
    return ""


def _build_stream_done():
    """构建流式结束标记
    
    Returns:
        str: SSE格式数据
    """
    data = {
        "id": "chatcmpl-" + str(int(time.time() * 1000)),
        "object": "chat.completion.chunk",
        "created": int(time.time()),
        "model": "deepseek-chat",
        "choices": [{
            "index": 0,
            "delta": {},
            "finish_reason": "stop",
        }]
    }
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\ndata: [DONE]\n\n"


def _build_stream_chunk(chunk_type, content):
    """构建通用流式数据块
    
    Args:
        chunk_type: 块类型
        content: 内容
        
    Returns:
        str: SSE格式数据
    """
    return _build_stream_content_chunk(content)


@frappe.whitelist(allow_guest=True)
def list_erp_tools():
    """获取ERP工具列表
    
    Returns:
        dict: 工具列表
    """
    all_tools = tool_registry.get_all_tools()
    enabled_tools = [t for t in all_tools if is_tool_enabled(t["name"])]
    
    result = {
        "total": len(enabled_tools),
        "tools": enabled_tools,
    }
    
    # 使用download类型返回原始JSON
    frappe.response["type"] = "download"
    frappe.response["content_type"] = "application/json"
    frappe.response["filename"] = "tools.json"
    frappe.response["display_content_as"] = "inline"
    frappe.response["filecontent"] = json.dumps(result, ensure_ascii=False)
    
    return
