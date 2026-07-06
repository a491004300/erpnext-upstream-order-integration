"""上游系统对接 API - 接收上游推送的订单数据"""

import frappe
import json
import time
from ai_erp.services.upstream_service import (
    validate_api_key,
    process_upstream_order,
    check_idempotency,
    get_existing_order_info
)


def _get_client_ip():
    """获取客户端IP地址"""
    x_forwarded_for = frappe.get_request_header("X-Forwarded-For", "")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()

    x_real_ip = frappe.get_request_header("X-Real-IP", "")
    if x_real_ip:
        return x_real_ip

    return frappe.get_request_header("REMOTE_ADDR", "")


def _get_request_start_time():
    """获取请求开始时间（用于计算耗时）"""
    if not hasattr(frappe.local, 'request_start_time'):
        frappe.local.request_start_time = time.time()
    return frappe.local.request_start_time


def _create_access_log(api_key_name=None, upstream_name=None, endpoint=None,
                       method=None, upstream_order_no=None, request_data=None,
                       response_data=None, response_status=None, is_success=True,
                       error_message=None):
    """创建API访问日志

    Args:
        api_key_name: API Key记录名
        upstream_name: 上游名称
        endpoint: API端点
        method: 请求方法
        upstream_order_no: 上游订单号
        request_data: 请求数据
        response_data: 响应数据
        response_status: 响应状态码
        is_success: 是否成功
        error_message: 错误信息
    """
    try:
        # 计算耗时
        duration_ms = int((time.time() - _get_request_start_time()) * 1000)

        # 使用db.sql直接插入，避免权限问题
        frappe.db.sql("""
            INSERT INTO `tabAPI Access Log`
            (name, creation, modified, owner, api_key, upstream_name, endpoint, method,
             upstream_order_no, request_time, ip_address, duration_ms, response_status,
             is_success, request_data, response_data, error_message)
            VALUES
            (%(name)s, %(creation)s, %(modified)s, %(owner)s, %(api_key)s, %(upstream_name)s,
             %(endpoint)s, %(method)s, %(upstream_order_no)s, %(request_time)s, %(ip_address)s,
             %(duration_ms)s, %(response_status)s, %(is_success)s, %(request_data)s,
             %(response_data)s, %(error_message)s)
        """, {
            "name": frappe.generate_hash(length=10),
            "creation": frappe.utils.now(),
            "modified": frappe.utils.now(),
            "owner": "Administrator",
            "api_key": api_key_name,
            "upstream_name": upstream_name,
            "endpoint": endpoint,
            "method": method,
            "upstream_order_no": upstream_order_no,
            "request_time": frappe.utils.now(),
            "ip_address": _get_client_ip(),
            "duration_ms": duration_ms,
            "response_status": response_status,
            "is_success": 1 if is_success else 0,
            "request_data": frappe.as_json(request_data) if request_data else None,
            "response_data": frappe.as_json(response_data) if response_data else None,
            "error_message": error_message,
        })
        frappe.db.commit()

    except Exception as e:
        # 日志记录失败不影响主流程
        frappe.log_error(f"创建API访问日志失败: {str(e)}", "API Access Log Error")


@frappe.whitelist(allow_guest=True)
def create_purchase_order(**kwargs):
    """创建采购订单 - 上游系统对接接口

    请求方式: POST
    认证方式: X-API-Key 头

    请求参数:
    {
        "upstream_order_no": "SO202606260001",
        "supplier_name": "上游供应商A",
        "items": [...]
    }
    """
    endpoint = "/api/method/ai_erp.api.upstream_api.create_purchase_order"
    method = "POST"
    api_key_name = None
    upstream_name = None

    try:
        # 1. 获取并验证 API Key
        api_key = _get_api_key_from_header()
        auth_result = validate_api_key(api_key)

        if not auth_result["valid"]:
            response = _error_response(
                code="AUTH_FAILED",
                message="API Key 无效或已禁用",
                http_status=401
            )
            _create_access_log(
                api_key_name=api_key,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                response_data=response,
                response_status=401,
                is_success=False,
                error_message="API Key 无效或已禁用"
            )
            return response

        key_info = auth_result["key_info"]
        api_key_name = key_info["name"]
        upstream_name = key_info.get("upstream_name")

        # 2. 获取请求数据
        data = frappe.form_dict
        data.pop("cmd", None)
        data.pop("csrf_token", None)

        upstream_order_no = data.get("upstream_order_no")

        # 3. 参数校验
        validation_error = _validate_request_data(data)
        if validation_error:
            response = _error_response(
                code="VALIDATION_ERROR",
                message="参数校验失败",
                details=validation_error,
                http_status=400
            )
            _create_access_log(
                api_key_name=api_key_name,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                upstream_order_no=upstream_order_no,
                request_data=data,
                response_data=response,
                response_status=400,
                is_success=False,
                error_message="参数校验失败"
            )
            return response

        # 4. 幂等检查
        existing = check_idempotency(key_info["name"], data.get("upstream_order_no"))
        if existing:
            result = get_existing_order_info(key_info["name"], data.get("upstream_order_no"))
            response = _success_response(result)
            _create_access_log(
                api_key_name=api_key_name,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                upstream_order_no=upstream_order_no,
                request_data=data,
                response_data=response,
                response_status=200,
                is_success=True
            )
            return response

        # 5. 处理订单
        result = process_upstream_order(data, key_info)
        response = _success_response(result)
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            upstream_order_no=upstream_order_no,
            request_data=data,
            response_data=response,
            response_status=200,
            is_success=True
        )
        return response

    except frappe.ValidationError as e:
        response = _error_response(
            code="VALIDATION_ERROR",
            message=str(e),
            http_status=400
        )
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            response_data=response,
            response_status=400,
            is_success=False,
            error_message=str(e)
        )
        return response

    except Exception as e:
        frappe.log_error(f"上游订单处理失败: {str(e)}", "Upstream Order Error")
        response = _error_response(
            code="INTERNAL_ERROR",
            message=f"服务器内部错误: {str(e)}",
            http_status=500
        )
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            response_data=response,
            response_status=500,
            is_success=False,
            error_message=str(e)
        )
        return response


@frappe.whitelist(allow_guest=True)
def query_order_status(upstream_order_no):
    """查询订单状态"""
    endpoint = "/api/method/ai_erp.api.upstream_api.query_order_status"
    method = "GET"
    api_key_name = None
    upstream_name = None

    try:
        api_key = _get_api_key_from_header()
        auth_result = validate_api_key(api_key)

        if not auth_result["valid"]:
            response = _error_response(
                code="AUTH_FAILED",
                message="API Key 无效或已禁用",
                http_status=401
            )
            _create_access_log(
                api_key_name=api_key,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                upstream_order_no=upstream_order_no,
                response_data=response,
                response_status=401,
                is_success=False,
                error_message="API Key 无效或已禁用"
            )
            return response

        key_info = auth_result["key_info"]
        api_key_name = key_info["name"]
        upstream_name = key_info.get("upstream_name")

        existing = check_idempotency(key_info["name"], upstream_order_no)

        if not existing:
            response = _error_response(
                code="NOT_FOUND",
                message=f"未找到订单号 {upstream_order_no} 对应的记录",
                http_status=404
            )
            _create_access_log(
                api_key_name=api_key_name,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                upstream_order_no=upstream_order_no,
                response_data=response,
                response_status=404,
                is_success=False,
                error_message=f"未找到订单号 {upstream_order_no}"
            )
            return response

        result = get_existing_order_info(key_info["name"], upstream_order_no)
        response = _success_response(result)
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            upstream_order_no=upstream_order_no,
            response_data=response,
            response_status=200,
            is_success=True
        )
        return response

    except Exception as e:
        frappe.log_error(f"查询订单状态失败: {str(e)}", "Query Order Status Error")
        response = _error_response(
            code="INTERNAL_ERROR",
            message=f"服务器内部错误: {str(e)}",
            http_status=500
        )
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            upstream_order_no=upstream_order_no,
            response_data=response,
            response_status=500,
            is_success=False,
            error_message=str(e)
        )
        return response


@frappe.whitelist(allow_guest=True)
def test_connection():
    """测试 API 连接 - 验证 API Key 是否有效"""
    endpoint = "/api/method/ai_erp.api.upstream_api.test_connection"
    method = "GET"
    api_key_name = None
    upstream_name = None

    try:
        api_key = _get_api_key_from_header()
        auth_result = validate_api_key(api_key)

        if not auth_result["valid"]:
            response = _error_response(
                code="AUTH_FAILED",
                message="API Key 无效或已禁用",
                http_status=401
            )
            _create_access_log(
                api_key_name=api_key,
                upstream_name=upstream_name,
                endpoint=endpoint,
                method=method,
                response_data=response,
                response_status=401,
                is_success=False,
                error_message="API Key 无效或已禁用"
            )
            return response

        key_info = auth_result["key_info"]
        api_key_name = key_info["name"]
        upstream_name = key_info.get("upstream_name")

        response = _success_response({
            "status": "connected",
            "message": "API 连接正常",
            "upstream_name": key_info.get("upstream_name"),
            "auto_submit": key_info.get("auto_submit"),
        })
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            response_data=response,
            response_status=200,
            is_success=True
        )
        return response

    except Exception as e:
        response = _error_response(
            code="INTERNAL_ERROR",
            message=f"连接测试失败: {str(e)}",
            http_status=500
        )
        _create_access_log(
            api_key_name=api_key_name,
            upstream_name=upstream_name,
            endpoint=endpoint,
            method=method,
            response_data=response,
            response_status=500,
            is_success=False,
            error_message=str(e)
        )
        return response


def _get_api_key_from_header():
    """从请求头获取 API Key

    使用 X-API-Key 自定义头，避免 Frappe 拦截 Authorization 头

    Returns:
        str: API Key
    """
    api_key = frappe.get_request_header("X-API-Key", "")

    if api_key:
        return api_key

    auth_header = frappe.get_request_header("X-Authorization", "")
    if auth_header.startswith("Bearer "):
        return auth_header[7:]

    return None


def _validate_request_data(data):
    """校验请求数据"""
    errors = []

    if not data.get("upstream_order_no"):
        errors.append({"field": "upstream_order_no", "message": "上游订单号不能为空"})

    if not data.get("supplier_name"):
        errors.append({"field": "supplier_name", "message": "供应商名称不能为空"})

    if not data.get("items"):
        errors.append({"field": "items", "message": "商品明细不能为空"})
    elif not isinstance(data.get("items"), list):
        errors.append({"field": "items", "message": "商品明细必须是数组"})
    else:
        for i, item in enumerate(data.get("items", [])):
            if not item.get("item_code"):
                errors.append({"field": f"items[{i}].item_code", "message": "商品编码不能为空"})
            if not item.get("item_name"):
                errors.append({"field": f"items[{i}].item_name", "message": "商品名称不能为空"})
            if item.get("qty") is None:
                errors.append({"field": f"items[{i}].qty", "message": "商品数量不能为空"})
            elif not isinstance(item.get("qty"), (int, float)) or item.get("qty") == 0:
                errors.append({"field": f"items[{i}].qty", "message": "商品数量不能为0（正数为正常采购，负数为退货）"})

    return errors


def _success_response(data):
    """构建成功响应"""
    return {
        "success": True,
        "data": data
    }


def _error_response(code, message, details=None, http_status=400):
    """构建错误响应"""
    response = {
        "success": False,
        "error": {
            "code": code,
            "message": message
        }
    }

    if details:
        response["error"]["details"] = details

    frappe.response["http_status_code"] = http_status

    return response
