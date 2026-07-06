"""Debug日志模块 - 记录AI对话完整链路便于审查问题

设计目标：
1. 记录所有AI对话：用户发问、工具调用、AI回复、SSE事件、前端渲染结果
2. 按日期/账号/session_id组织本地文件，便于定位问题
3. 纯文本紧凑格式，控制存储大小
4. 开发阶段默认开启，生产环境通过环境变量控制

文件组织：
  /tmp/ai_debug/
    └── 2026-07-03/
        ├── admin_gik45rdkcs.log          # 按账号_session_id
        └── admin_gl6q2n6112.log

每条日志格式：
  [HH:MM:SS.mmm] [EVENT_TYPE] 内容...
"""

import os
import time
import json
import threading
from datetime import datetime

# Debug模式开关（开发阶段默认开启，生产环境设AI_ERP_DEBUG=0关闭）
# 多重判断：环境变量AI_ERP_DEBUG未设置或为空时默认开启
_ENV_DEBUG = os.environ.get("AI_ERP_DEBUG", "")
# 开发阶段默认开启：环境变量未设置或为"1"/"true"/"yes"时开启
DEBUG_MODE = _ENV_DEBUG.lower() not in ("0", "false", "no", "off")

# 日志根目录（使用/tmp避免权限问题，容器内可写）
DEBUG_LOG_ROOT = "/tmp/ai_debug"

# 线程锁，防止并发写入冲突
_FILE_LOCK = threading.Lock()


def _get_log_file_path(user: str, conversation_id: str) -> str:
    """获取日志文件路径

    按日期分目录，文件名格式：{user}_{conversation_id}.log
    路径示例：/tmp/ai_debug/2026-07-03/admin_gik45rdkcs.log
    """
    today = datetime.now().strftime("%Y-%m-%d")
    # 清理用户名中的特殊字符，避免路径问题
    safe_user = "".join(c for c in str(user) if c.isalnum() or c in "_-.")
    if not safe_user:
        safe_user = "anonymous"
    date_dir = os.path.join(DEBUG_LOG_ROOT, today)
    return os.path.join(date_dir, f"{safe_user}_{conversation_id}.log")


def _write_log(user: str, conversation_id: str, event_type: str, content, max_len: int = 5000):
    """写入debug日志（内部函数）

    Args:
        user: 登录账号
        conversation_id: 会话ID
        event_type: 事件类型（USER_INPUT/ASSISTANT_REPLY/TOOL_CALL/TOOL_RESULT/SSE_EVENT/RENDER_RESULT/ERROR/SYSTEM）
        content: 日志内容，任意类型（dict/list/str会JSON序列化，其他转str）
        max_len: 单条日志最大长度，超过截断（默认5000字符，控制文件大小）
    """
    if not DEBUG_MODE:
        return
    if not conversation_id:
        return

    try:
        # 序列化内容
        if isinstance(content, (dict, list)):
            content_str = json.dumps(content, ensure_ascii=False, default=str)
        else:
            content_str = str(content)

        # 截断过长内容
        if len(content_str) > max_len:
            content_str = content_str[:max_len] + f"...[截断，总长{len(content_str)}字符]"

        # 时间戳
        timestamp = datetime.now().strftime("%H:%M:%S.") + f"{int(time.time() * 1000) % 1000:03d}"

        # 构建日志行
        log_line = f"[{timestamp}] [{event_type}] {content_str}\n"

        # 获取文件路径并写入
        log_path = _get_log_file_path(user, conversation_id)
        os.makedirs(os.path.dirname(log_path), exist_ok=True)

        with _FILE_LOCK:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(log_line)
    except Exception as e:
        # 日志记录失败不影响主流程，仅在stderr输出
        import sys
        sys.stderr.write(f"[debug_logger] 写入失败: {e}\n")


# ========== 对外API ==========

def log_user_input(user: str, conversation_id: str, message: str):
    """记录用户输入"""
    _write_log(user, conversation_id, "USER_INPUT", message)


def log_assistant_reply(user: str, conversation_id: str, content: str, tool_calls=None, reasoning=None):
    """记录AI回复（含工具调用和思考内容）"""
    data = {
        "content": content,
        "tool_calls": tool_calls,
        "reasoning_len": len(reasoning) if reasoning else 0,
    }
    _write_log(user, conversation_id, "ASSISTANT_REPLY", data)


def log_tool_call(user: str, conversation_id: str, tool_name: str, args: dict):
    """记录工具调用开始"""
    _write_log(user, conversation_id, "TOOL_CALL", {"tool": tool_name, "args": args})


def log_tool_result(user: str, conversation_id: str, tool_name: str, success: bool, result=None, error=None, duration=None):
    """记录工具执行结果"""
    data = {
        "tool": tool_name,
        "success": success,
        "duration_sec": duration,
        "result": result,
        "error": error,
    }
    _write_log(user, conversation_id, "TOOL_RESULT", data)


def log_sse_event(user: str, conversation_id: str, event_type: str, data: dict):
    """记录SSE事件发送到前端的情况"""
    _write_log(user, conversation_id, f"SSE_{event_type}", data, max_len=2000)


def log_llm_request(user: str, conversation_id: str, messages_count: int, tools_count: int, loop_index: int):
    """记录大模型API请求"""
    data = {
        "messages_count": messages_count,
        "tools_count": tools_count,
        "loop_index": loop_index,
    }
    _write_log(user, conversation_id, "LLM_REQUEST", data)


def log_llm_response(user: str, conversation_id: str, content_len: int, tool_calls_count: int, reasoning_len: int):
    """记录大模型API响应"""
    data = {
        "content_len": content_len,
        "tool_calls_count": tool_calls_count,
        "reasoning_len": reasoning_len,
    }
    _write_log(user, conversation_id, "LLM_RESPONSE", data)


def log_error(user: str, conversation_id: str, error_msg: str, context=None):
    """记录错误"""
    data = {"error": error_msg, "context": context}
    _write_log(user, conversation_id, "ERROR", data)


def log_system(user: str, conversation_id: str, message: str):
    """记录系统事件（如对话开始、结束等）"""
    _write_log(user, conversation_id, "SYSTEM", message)


def log_render_result(user: str, conversation_id: str, final_html: str):
    """记录前端最终渲染结果（通过API回传）

    这是前端展示给用户的最终HTML内容，用于对比AI原始回复，
    定位渲染问题（如undefined是AI生成还是渲染导致）
    """
    _write_log(user, conversation_id, "RENDER_RESULT", final_html, max_len=10000)


def is_debug_enabled() -> bool:
    """检查debug模式是否开启"""
    return DEBUG_MODE


def get_debug_status() -> dict:
    """获取debug模式状态信息（供API查询）"""
    return {
        "enabled": DEBUG_MODE,
        "log_root": DEBUG_LOG_ROOT,
        "env_var": f"AI_ERP_DEBUG={_ENV_DEBUG!r}",
        "note": "开发阶段默认开启，设置AI_ERP_DEBUG=0可关闭",
    }
