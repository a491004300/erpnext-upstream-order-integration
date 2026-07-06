"""Agent核心模块 - 思考-行动-观察循环

实现ReAct模式的Agent，支持：
- 多轮工具调用的思考循环
- 错误由AI内部处理，不暴露给用户
- 只返回最终结果，中间过程内部消化
- 清晰的错误处理
"""

import json
import frappe
from ai_erp.ai import llm_service
from ai_erp.ai import tool_registry
from ai_erp.ai import tool_executor
from ai_erp.ai.prompt_templates import get_system_prompt


class Agent:
    """ERP智能体 - 处理用户请求并调用工具
    
    核心设计原则：
    1. 错误不暴露给用户，由AI内部处理
    2. 中间过程内部消化，只返回最终结果
    3. 支持多轮工具调用，直到完成用户请求
    """
    
    def __init__(self, conversation_id=None):
        """
        Args:
            conversation_id: 对话ID
        """
        self.conversation_id = conversation_id
        self.tools = tool_registry.get_all_tools()
        self.max_iterations = 5  # 最大迭代次数
    
    def run(self, user_message, history=None):
        """运行Agent处理用户消息
        
        Args:
            user_message: 用户消息
            history: 历史消息列表
            
        Returns:
            dict: {
                "answer": str,           # 最终回答（给用户看的）
                "need_confirmation": bool,  # 是否需要确认
                "pending_action": dict,     # 待确认的操作
            }
        """
        history = history or []
        
        # 初始化消息列表（只包含role和content，避免tool_calls格式问题）
        messages = [
            {"role": "system", "content": get_system_prompt()},
            *history,
            {"role": "user", "content": user_message},
        ]
        
        iteration = 0
        final_answer = None
        need_confirmation = False
        pending_action = None
        
        while iteration < self.max_iterations:
            iteration += 1
            
            try:
                # 1. 思考：调用LLM决定下一步动作
                response = llm_service.call_llm(messages, tools=self.tools)
                
                # 2. 判断是否有工具调用
                tool_calls = response.get("tool_calls", [])
                
                if not tool_calls:
                    # 没有工具调用，直接返回回答
                    final_answer = response.get("content", "好的，我明白了。")
                    break
                
                # 3. 检查是否有创建类工具（需要确认）
                create_tool = self._find_create_tool(tool_calls)
                if create_tool and iteration == 1:
                    # 需要用户确认 - 这是唯一需要打断用户的情况
                    need_confirmation = True
                    pending_action = {
                        "tool": create_tool["name"],
                        "params": create_tool["arguments"],
                    }
                    
                    from ai_erp.ai.prompt_templates import build_confirmation_preview
                    preview = build_confirmation_preview(pending_action)
                    
                    final_answer = preview
                    break
                
                # 4. 执行工具调用（内部处理，不暴露给用户）
                tool_results = self._execute_tools(tool_calls)
                
                # 5. 观察：将工具结果添加到消息中，让AI继续处理
                # 错误信息也包含在内，让AI决定如何处理
                results_text = self._format_tool_results_for_llm(tool_results)
                
                # 将助手回复和工具结果添加到消息历史
                messages.append({
                    "role": "assistant",
                    "content": response.get("content", ""),
                })
                
                messages.append({
                    "role": "user",
                    "content": f"[工具执行结果]\n{results_text}\n\n请根据以上结果继续处理用户的请求。如果有错误，请尝试其他方式。如果已经完成，请直接给出最终回复。",
                })
                
            except Exception as e:
                # 内部异常，记录但不暴露给用户
                frappe.log_error(
                    title=f"Agent Execution Error (Iteration {iteration})",
                    message=f"Message: {user_message}\nError: {str(e)}",
                )
                # 添加错误消息，让AI尝试恢复
                messages.append({
                    "role": "user",
                    "content": f"执行过程中发生错误：{str(e)}。请尝试其他方式完成任务。",
                })
        
        # 如果达到最大迭代次数还没有最终回答
        if final_answer is None:
            # 让AI总结一下
            messages.append({
                "role": "user",
                "content": "请总结一下目前的进展，给用户一个最终回复。",
            })
            try:
                response = llm_service.call_llm(messages, tools=[])
                final_answer = response.get("content", "任务已完成。")
            except Exception as e:
                final_answer = "抱歉，处理过程中遇到一些问题，请稍后重试。"
        
        return {
            "answer": final_answer,
            "need_confirmation": need_confirmation,
            "pending_action": pending_action,
        }
    
    def _find_create_tool(self, tool_calls):
        """查找创建类工具"""
        for tc in tool_calls:
            if tc["name"].startswith("create_") or tc["name"] == "quick_sale":
                return tc
        return None
    
    def _execute_tools(self, tool_calls):
        """执行多个工具调用（内部处理）
        
        Args:
            tool_calls: 工具调用列表
            
        Returns:
            list: 工具执行结果列表
        """
        results = []
        for tc in tool_calls:
            try:
                result = tool_executor.execute_tool(
                    tc["name"], tc["arguments"], self.conversation_id,
                )
                results.append({
                    "tool": tc["name"],
                    "arguments": tc["arguments"],
                    "success": result["success"],
                    "result": result.get("result"),
                    "error": result.get("error"),
                })
            except Exception as e:
                results.append({
                    "tool": tc["name"],
                    "arguments": tc["arguments"],
                    "success": False,
                    "result": None,
                    "error": str(e),
                })
        return results
    
    def _format_tool_results_for_llm(self, tool_results):
        """格式化工具结果（给LLM看的，包含错误信息）"""
        lines = ["工具执行结果："]
        for i, result in enumerate(tool_results, 1):
            tool_name = result["tool"]
            if result["success"]:
                lines.append(f"\n工具{i}：{tool_name}（成功）")
                try:
                    lines.append(f"结果：{json.dumps(result['result'], ensure_ascii=False, indent=2)}")
                except:
                    lines.append(f"结果：{str(result['result'])}")
            else:
                lines.append(f"\n工具{i}：{tool_name}（失败）")
                lines.append(f"错误：{result.get('error', '未知错误')}")
                lines.append(f"参数：{json.dumps(result['arguments'], ensure_ascii=False)}")
        return "\n".join(lines)
