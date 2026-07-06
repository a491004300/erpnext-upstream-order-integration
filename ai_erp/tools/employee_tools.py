"""员工管理工具 - 搜索、查询、创建、列出员工信息

本模块提供基于 ERPNext Employee 文档的 AI 工具函数，覆盖员工
的搜索、详情查询、新建以及按部门/状态/职位筛选列表等常用场景。
所有工具通过 tool_registry 注册，供 LLM Function Calling 调用。
"""

import frappe
from ai_erp.ai.tool_registry import register_tool


@register_tool(
    name="search_employee",
    description="搜索员工，支持按姓名、员工编号模糊搜索。",
    parameters={
        "type": "object",
        "properties": {
            "keyword": {
                "type": "string",
                "description": "搜索关键词（姓名或员工编号，必填）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认10）"
            }
        },
        "required": ["keyword"]
    }
)
def search_employee(keyword, limit=10):
    """按姓名或员工编号模糊搜索员工

    使用 or_filters 实现"姓名 OR 编号"的模糊匹配，
    返回员工的基本信息列表及匹配数量。
    """
    try:
        # 按姓名或员工编号进行模糊匹配（任一命中即返回）
        employees = frappe.get_all(
            "Employee",
            or_filters=[
                ["employee_name", "like", f"%{keyword}%"],
                ["name", "like", f"%{keyword}%"],
            ],
            fields=[
                "name",
                "employee_name",
                "designation",
                "department",
                "status",
                "company",
                "employment_type",
            ],
            limit=limit,
        )

        return {
            "success": True,
            "result": {
                "employees": employees,
                "count": len(employees),
            },
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="get_employee_details",
    description="查询员工详细信息，包括基本信息、联系方式、薪资信息、部门、职位等。",
    parameters={
        "type": "object",
        "properties": {
            "employee": {
                "type": "string",
                "description": "员工编号或姓名（必填）"
            }
        },
        "required": ["employee"]
    }
)
def get_employee_details(employee):
    """查询员工详细信息

    通过 frappe.get_doc 获取完整的 Employee 文档，
    并提取关键的字段返回给调用方。
    """
    try:
        # 获取员工文档（employee 可为编号或姓名）
        emp = frappe.get_doc("Employee", employee)

        # 组装需要返回的关键字段
        result = {
            "name": emp.name,
            "employee_name": emp.employee_name,
            "gender": emp.gender,
            "date_of_birth": emp.date_of_birth,
            "date_of_joining": emp.date_of_joining,
            "designation": emp.designation,
            "department": emp.department,
            "branch": emp.branch,
            "employment_type": emp.employment_type,
            "status": emp.status,
            "company": emp.company,
            "cell_number": emp.cell_number,
            "personal_email": emp.personal_email,
            "prefered_email": emp.prefered_email,
            "salary_mode": emp.salary_mode,
            "bank_name": emp.bank_name,
            "bank_ac_no": emp.bank_ac_no,
            "salary_currency": emp.salary_currency,
            "pay_frequency": emp.pay_frequency,
        }

        return {"success": True, "result": result}
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="create_employee",
    description="创建新员工。需要姓名、性别、出生日期、入职日期，其他信息可选。",
    parameters={
        "type": "object",
        "properties": {
            "first_name": {
                "type": "string",
                "description": "名字（必填）"
            },
            "last_name": {
                "type": "string",
                "description": "姓氏（可选）"
            },
            "gender": {
                "type": "string",
                "description": "性别：Male/Female/Other（必填）"
            },
            "date_of_birth": {
                "type": "string",
                "description": "出生日期，格式 YYYY-MM-DD（必填）"
            },
            "date_of_joining": {
                "type": "string",
                "description": "入职日期，格式 YYYY-MM-DD（必填）"
            },
            "designation": {
                "type": "string",
                "description": "职位（可选）"
            },
            "department": {
                "type": "string",
                "description": "部门（可选）"
            },
            "company": {
                "type": "string",
                "description": "公司（可选，默认取系统默认公司）"
            },
            "cell_number": {
                "type": "string",
                "description": "手机号（可选）"
            },
            "personal_email": {
                "type": "string",
                "description": "个人邮箱（可选）"
            },
            "salary_mode": {
                "type": "string",
                "description": "薪资支付方式：Bank/Cash/Cheque（可选）"
            },
            "bank_name": {
                "type": "string",
                "description": "银行名称（可选）"
            },
            "bank_ac_no": {
                "type": "string",
                "description": "银行账号（可选）"
            }
        },
        "required": ["first_name", "gender", "date_of_birth", "date_of_joining"]
    }
)
def create_employee(first_name, gender, date_of_birth, date_of_joining,
                    last_name=None, designation=None, department=None, company=None,
                    cell_number=None, personal_email=None, salary_mode=None,
                    bank_name=None, bank_ac_no=None):
    """创建新员工

    组装 Employee 文档字段并插入数据库。若未指定公司，则
    从 GlobalDefaults 读取系统默认公司。
    """
    try:
        # 未指定公司时，取系统默认公司
        if not company:
            company = frappe.db.get_single_value("Global Defaults", "default_company")

        # 组装 Employee 文档
        emp = frappe.get_doc({
            "doctype": "Employee",
            "first_name": first_name,
            "last_name": last_name,
            "gender": gender,
            "date_of_birth": date_of_birth,
            "date_of_joining": date_of_joining,
            "company": company,
        })

        # 设置可选字段（仅当传值时写入，避免覆盖默认值）
        if designation:
            emp.designation = designation
        if department:
            emp.department = department
        if cell_number:
            emp.cell_number = cell_number
        if personal_email:
            emp.personal_email = personal_email
        if salary_mode:
            emp.salary_mode = salary_mode
        if bank_name:
            emp.bank_name = bank_name
        if bank_ac_no:
            emp.bank_ac_no = bank_ac_no

        # 插入数据库（忽略权限检查，便于 AI 后台调用）
        emp.insert(ignore_permissions=True)

        return {
            "success": True,
            "result": {
                "docname": emp.name,
                "employee_name": emp.employee_name,
                "message": "员工已创建",
            },
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}


@register_tool(
    name="list_employees",
    description="列出员工，支持按部门、状态、职位筛选。",
    parameters={
        "type": "object",
        "properties": {
            "department": {
                "type": "string",
                "description": "部门筛选（可选）"
            },
            "status": {
                "type": "string",
                "description": "状态筛选：Active/Inactive/Left/Suspended（可选）"
            },
            "designation": {
                "type": "string",
                "description": "职位筛选（可选）"
            },
            "limit": {
                "type": "number",
                "description": "返回数量（默认20）"
            }
        },
        "required": []
    }
)
def list_employees(department=None, status=None, designation=None, limit=20):
    """按部门、状态、职位筛选员工列表

    仅将传入的字段加入 filters，未传入的字段不参与过滤，
    以保证筛选条件的可组合性。
    """
    try:
        # 构建过滤条件（仅包含传入的字段）
        filters = {}
        if department:
            filters["department"] = department
        if status:
            filters["status"] = status
        if designation:
            filters["designation"] = designation

        # 查询员工列表
        employees = frappe.get_all(
            "Employee",
            filters=filters,
            fields=[
                "name",
                "employee_name",
                "designation",
                "department",
                "status",
                "company",
            ],
            limit=limit,
        )

        return {
            "success": True,
            "result": {
                "employees": employees,
                "count": len(employees),
            },
        }
    except Exception as e:
        # 捕获异常并返回错误信息
        return {"success": False, "error": str(e)}
