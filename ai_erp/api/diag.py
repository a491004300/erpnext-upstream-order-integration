"""诊断 API - 强制同步 ai_erp DocType"""
import os
import frappe


@frappe.whitelist(allow_guest=True)
def force_sync_doctypes():
    """强制同步 ai_erp 的所有 DocType（通过直接导入 JSON 文件）"""
    results = {}

    # 1. 确保 Module Def 存在
    if not frappe.db.exists('Module Def', 'AI Core'):
        try:
            md = frappe.get_doc({
                'doctype': 'Module Def',
                'module_name': 'AI Core',
                'module': 'AI Core',
                'app_name': 'ai_erp',
                'custom': 1
            })
            md.insert(ignore_permissions=True)
            frappe.db.commit()
            results['Module Def'] = '已创建'
        except Exception as e:
            results['Module Def'] = f'创建失败: {e}'
    else:
        results['Module Def'] = '已存在'

    # 2. 检查 installed_apps
    installed_apps = frappe.get_installed_apps()
    results['installed_apps'] = list(installed_apps)

    # 3. 直接导入 DocType JSON 文件
    app_path = frappe.get_app_path('ai_erp')
    doctype_dir = os.path.join(app_path, 'ai_core', 'doctype')
    results['doctype_dir'] = doctype_dir
    results['doctype_dir_exists'] = os.path.exists(doctype_dir)

    if os.path.exists(doctype_dir):
        # 遍历所有 DocType 目录
        synced = []
        failed = []
        for dt_name in os.listdir(doctype_dir):
            dt_json_path = os.path.join(doctype_dir, dt_name, f'{dt_name}.json')
            if os.path.exists(dt_json_path):
                try:
                    # 使用 frappe 的 import_file_by_path 导入
                    from frappe.modules.import_file import import_file_by_path
                    import_file_by_path(dt_json_path, force=True)
                    synced.append(dt_name)
                except Exception as e:
                    failed.append(f'{dt_name}: {e}')

        results['synced'] = synced
        results['failed'] = failed
        frappe.db.commit()

    # 4. 检查 DocType 是否存在
    doctypes = [
        'AI Conversation', 'AI Conversation Message', 'AI ERP Settings',
        'AI User Memory', 'AI Interaction Log', 'AI Error Log',
        'AI Tool Call', 'AI Tool Execution Log', 'AI Task Summary',
        'AI Optimization Record'
    ]
    for dt in doctypes:
        results[f'DocType: {dt}'] = bool(frappe.db.exists('DocType', dt))

    return results


@frappe.whitelist(allow_guest=True)
def check_doctypes():
    """检查 AI Core Module Def 和 DocType 状态"""
    results = {}
    md_exists = frappe.db.exists('Module Def', 'AI Core')
    results['Module Def AI Core'] = bool(md_exists)

    doctypes = [
        'AI Conversation', 'AI Conversation Message', 'AI ERP Settings',
        'AI User Memory', 'AI Interaction Log', 'AI Error Log',
        'AI Tool Call', 'AI Tool Execution Log', 'AI Task Summary',
        'AI Optimization Record'
    ]
    for dt in doctypes:
        results[f'DocType: {dt}'] = bool(frappe.db.exists('DocType', dt))

    return results


@frappe.whitelist(allow_guest=True)
def import_upstream_doctypes():
    """强制导入上游对接相关的 DocType"""
    app_path = frappe.get_app_path('ai_erp')
    doctype_dir = os.path.join(app_path, 'ai_core', 'doctype')
    
    doctypes = ['upstream_api_key', 'upstream_order_map', 'api_access_log']
    results = {}
    
    # 先检查 Module Def 详情
    try:
        md = frappe.get_doc("Module Def", "AI Core")
        results["module_def"] = {
            "name": md.name,
            "app_name": md.app_name,
            "module_name": md.module_name
        }
    except Exception as e:
        results["module_def"] = f"error: {str(e)}"
    
    for dt_name in doctypes:
        dt_json_path = os.path.join(doctype_dir, dt_name, f'{dt_name}.json')
        if os.path.exists(dt_json_path):
            try:
                from frappe.modules.import_file import import_file_by_path
                import_file_by_path(dt_json_path, force=True)
                results[dt_name] = 'success'
            except Exception as e:
                results[dt_name] = f'error: {str(e)}'
        else:
            results[dt_name] = 'file not found'
    
    frappe.db.commit()
    return results


@frappe.whitelist(allow_guest=True)
def check_upstream_items():
    """查询上游对接创建的 Item 数据，检查 name/item_code 是否被拼接"""
    items = frappe.db.sql("""
        SELECT name, item_code, item_name, item_group
        FROM tabItem
        WHERE item_code LIKE %s OR item_name LIKE %s
        ORDER BY creation DESC
        LIMIT 10
    """, ("%TEST-ITEM%", "%测试%"), as_dict=True)
    
    # 也查询用户提到的 PUR-ORD-2026-00016/00017 的 items
    po_items = frappe.db.sql("""
        SELECT poi.parent, poi.item_code, poi.item_name, i.name as item_name_field, i.item_code as item_code_field
        FROM `tabPurchase Order Item` poi
        LEFT JOIN tabItem i ON poi.item_code = i.name
        WHERE poi.parent IN (%s, %s)
    """, ("PUR-ORD-2026-00016", "PUR-ORD-2026-00017"), as_dict=True)
    
    # 检查 Item DocType 的显示配置
    item_doctype = frappe.db.get_value(
        "DocType", "Item",
        ["show_title_field_in_link", "title_field", "format", "autoname"],
        as_dict=True
    )
    
    return {
        "test_items": items,
        "po_items": po_items,
        "item_doctype_config": item_doctype
    }


@frappe.whitelist(allow_guest=True)
def check_import():
    """检查各模块导入是否正常"""
    results = {}
    test_steps = [
        ('1.导入stream_chat', lambda: __import__('ai_erp.api.stream_chat')),
        ('2.get_system_prompt', lambda: _test_get_system_prompt()),
        ('3.get_ai_settings', lambda: _test_get_ai_settings()),
        ('4.is_tool_enabled', lambda: _test_is_tool_enabled()),
        ('5.get_all_tools', lambda: _test_get_all_tools()),
        ('6.create_conversation', lambda: _test_create_conversation()),
        ('7.get_history', lambda: _test_get_history()),
        ('8.add_message', lambda: _test_add_message()),
        ('9.build_memory_context', lambda: _test_build_memory_context()),
        ('10._call_llm_stream', lambda: _test_call_llm_stream()),
    ]

    for label, func in test_steps:
        try:
            result = func()
            results[label] = f'OK: {result}'
        except Exception as e:
            import traceback
            results[label] = f'FAIL: {e}\n{traceback.format_exc()}'

    return results


def _test_get_system_prompt():
    from ai_erp.ai.prompt_templates import get_system_prompt
    prompt = get_system_prompt()
    return f'len={len(prompt)}'


def _test_get_ai_settings():
    from ai_erp.ai.prompt_templates import get_ai_settings
    settings = get_ai_settings()
    return f'keys={list(settings.keys())[:5]}'


def _test_is_tool_enabled():
    from ai_erp.ai.prompt_templates import is_tool_enabled
    return f'search_item={is_tool_enabled("search_item")}'


def _test_get_all_tools():
    from ai_erp.ai import tool_registry
    tools = tool_registry.get_all_tools()
    return f'count={len(tools)}'


def _test_create_conversation():
    from ai_erp.ai import context_manager
    cid = context_manager.create_conversation()
    return f'cid={cid}'


def _test_get_history():
    from ai_erp.ai import context_manager
    history = context_manager.get_history('test', limit=10)
    return f'count={len(history)}'


def _test_add_message():
    from ai_erp.ai import context_manager
    return 'skip (避免写入测试数据)'


def _test_build_memory_context():
    from ai_erp.ai import memory_manager
    ctx = memory_manager.build_memory_context()
    return f'len={len(ctx) if ctx else 0}'


def _test_call_llm_stream():
    from ai_erp.api.stream_chat import _call_llm_stream
    return f'func={_call_llm_stream}'
