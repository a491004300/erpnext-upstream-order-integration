"""LLM服务封装 - 支持OpenAI兼容的API调用"""

import json
import time
import frappe
import requests


def get_llm_config():
    """从系统设置获取LLM配置
    
    Returns:
        dict: 包含api_url、api_key、model的配置字典
    """
    return {
        "api_url": frappe.db.get_single_value("AI ERP Settings", "llm_api_url") or "https://api.openai.com/v1",
        "api_key": frappe.db.get_single_value("AI ERP Settings", "llm_api_key"),
        "model": frappe.db.get_single_value("AI ERP Settings", "llm_model") or "gpt-4o-mini",
    }


def call_llm(messages, tools=None, temperature=0.7):
    """调用LLM API，支持Function Calling
    
    Args:
        messages: 消息列表 [{"role": "user", "content": "..."}]
        tools: 工具定义列表（OpenAI Function Calling格式）
        temperature: 温度参数
    
    Returns:
        dict: {"content": str, "tool_calls": list}
    """
    config = get_llm_config()
    
    # 提前返回：未配置API Key
    if not config["api_key"]:
        frappe.throw("请先在AI ERP Settings中配置LLM API Key")
    
    # 构建请求体并发送请求
    payload = _build_payload(config, messages, tools, temperature)
    response = _send_request(config, payload)
    
    # 解析响应
    data = response.json()
    choice = data["choices"][0]["message"]
    
    return {
        "content": choice.get("content", ""),
        "tool_calls": _parse_tool_calls(choice.get("tool_calls")),
    }


def _build_payload(config, messages, tools, temperature):
    """构建LLM请求体

    Args:
        config: LLM配置
        messages: 消息列表
        tools: 工具定义列表
        temperature: 温度参数

    Returns:
        dict: 请求体
    """
    # 规范化消息格式，确保与API兼容
    normalized_messages = _normalize_messages(messages)

    payload = {
        "model": config["model"],
        "messages": normalized_messages,
        "temperature": temperature,
    }

    # 添加工具定义（如果提供）
    if tools:
        payload["tools"] = [
            {"type": "function", "function": tool}
            for tool in tools
        ]

    return payload


def _normalize_messages(messages):
    """规范化消息格式，确保与DeepSeek/OpenAI API兼容

    Args:
        messages: 原始消息列表

    Returns:
        list: 规范化后的消息列表
    """
    normalized = []
    for msg in messages:
        # 确保content是字符串
        content = msg.get("content", "")
        if content is None:
            content = ""

        entry = {
            "role": msg["role"],
            "content": content,
        }

        # 如果有tool_calls，确保格式正确
        if msg.get("tool_calls"):
            entry["tool_calls"] = _normalize_tool_calls(msg["tool_calls"])

        normalized.append(entry)

    return normalized


def _normalize_tool_calls(tool_calls):
    """规范化tool_calls格式

    Args:
        tool_calls: 原始工具调用列表

    Returns:
        list: 规范化后的工具调用列表
    """
    normalized = []
    for tc in tool_calls:
        # 处理两种格式：
        # 1. 标准格式: {id, type: "function", function: {name, arguments}}
        # 2. 简化格式: {id, name, arguments}
        if "function" in tc:
            # 已经是标准格式，确保有type字段
            normalized_tc = {
                "id": tc.get("id", ""),
                "type": "function",
                "function": tc["function"],
            }
        else:
            # 简化格式，转换为标准格式
            normalized_tc = {
                "id": tc.get("id", ""),
                "type": "function",
                "function": {
                    "name": tc.get("name", ""),
                    "arguments": json.dumps(tc.get("arguments", {}), ensure_ascii=False),
                },
            }
        normalized.append(normalized_tc)

    return normalized


def _send_request(config, payload):
    """发送HTTP请求到LLM API
    
    Args:
        config: LLM配置
        payload: 请求体
    
    Returns:
        requests.Response: HTTP响应对象
    """
    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }
    
    try:
        response = requests.post(
            f"{config['api_url']}/chat/completions",
            headers=headers,
            json=payload,
            timeout=60,
        )
        response.raise_for_status()
        return response
    except requests.exceptions.Timeout:
        frappe.throw("LLM API请求超时，请稍后重试")
    except requests.exceptions.ConnectionError:
        frappe.throw("无法连接LLM API，请检查网络或API地址配置")
    except requests.exceptions.HTTPError as e:
        frappe.throw(f"LLM API返回错误: {e.response.status_code} - {e.response.text[:200]}")


def _parse_tool_calls(raw_tool_calls):
    """解析LLM返回的工具调用信息
    
    Args:
        raw_tool_calls: 原始工具调用列表
    
    Returns:
        list: 解析后的工具调用列表
    """
    # 提前返回：无工具调用
    if not raw_tool_calls:
        return []
    
    parsed = []
    for tc in raw_tool_calls:
        parsed.append({
            "id": tc.get("id"),
            "name": tc["function"]["name"],
            "arguments": json.loads(tc["function"]["arguments"]),
        })
    return parsed
