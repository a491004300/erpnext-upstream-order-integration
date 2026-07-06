"""工具注册中心 - 管理所有可用的ERP操作工具"""

import inspect
import frappe
from functools import wraps

# 工具注册表
_TOOL_REGISTRY = {}


def register_tool(name, description, parameters):
    """工具注册装饰器
    
    Args:
        name: 工具名称
        description: 工具描述
        parameters: 参数Schema (JSON Schema格式)
    
    Returns:
        装饰器函数
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)
        
        # 注册工具到全局注册表
        _TOOL_REGISTRY[name] = {
            "name": name,
            "description": description,
            "parameters": parameters,
            "func": func,
        }
        return wrapper
    return decorator


def get_tool(name):
    """获取已注册的工具
    
    Args:
        name: 工具名称
    
    Returns:
        dict: 工具信息字典
    
    Raises:
        Exception: 工具未注册时抛出异常
    """
    tool = _TOOL_REGISTRY.get(name)
    # 提前返回：工具未注册
    if not tool:
        frappe.throw(f"工具 {name} 未注册")
    return tool


def get_all_tools():
    """获取所有已注册工具的Schema列表（用于LLM Function Calling）
    
    Returns:
        list: 工具Schema列表
    """
    return [
        {
            "name": t["name"],
            "description": t["description"],
            "parameters": t["parameters"],
        }
        for t in _TOOL_REGISTRY.values()
    ]


def list_tool_names():
    """列出所有工具名称
    
    Returns:
        list: 工具名称列表
    """
    return list(_TOOL_REGISTRY.keys())
