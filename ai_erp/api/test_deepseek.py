"""测试DeepSeek API的role=tool格式支持"""
import json
import requests
import frappe

from ai_erp.ai import llm_service


def test_tool_format():
    """测试DeepSeek是否支持role=tool格式"""
    config = llm_service.get_llm_config()

    frappe.log_error(f"API URL: {config.get('api_url')}", "DeepSeek Test")
    print('API URL:', config.get('api_url'))
    print('Model:', config.get('model'))

    # 测试消息：模拟工具调用后的场景（带reasoning_content）
    messages = [
        {"role": "system", "content": "你是ERP系统AI助手"},
        {"role": "user", "content": "帮我查一下矿泉水的库存"},
        {"role": "assistant", "content": "好的，我来查一下", "reasoning_content": "用户想查矿泉水的库存，我需要先搜索商品", "tool_calls": [
            {
                "id": "call_abc123",
                "type": "function",
                "function": {
                    "name": "search_item",
                    "arguments": json.dumps({"keyword": "矿泉水"})
                }
            }
        ]},
        {"role": "tool", "tool_call_id": "call_abc123", "content": "找到1个商品：矿泉水(KS-001)"}
    ]

    payload = {
        "model": config["model"],
        "messages": messages,
        "stream": False,
        "temperature": 0.7,
    }

    headers = {
        "Authorization": f"Bearer {config['api_key']}",
        "Content-Type": "application/json",
    }

    print('\n=== 发送的messages ===')
    for m in messages:
        print(f"  role={m['role']}, content={str(m.get('content', ''))[:50]}, tool_call_id={m.get('tool_call_id', '')}")

    print('\n=== 调用DeepSeek API ===')
    try:
        response = requests.post(
            f"{config['api_url']}/chat/completions",
            headers=headers,
            json=payload,
            timeout=30,
        )
        print(f'HTTP Status: {response.status_code}')

        if response.status_code == 200:
            data = response.json()
            content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
            print(f'回复内容: {content}')
            print(f'finish_reason: {data.get("choices", [{}])[0].get("finish_reason", "")}')
            return {"success": True, "content": content}
        else:
            error_text = response.text[:500]
            print(f'错误: {error_text}')
            return {"success": False, "error": error_text}
    except Exception as e:
        print(f'异常: {e}')
        return {"success": False, "error": str(e)}
