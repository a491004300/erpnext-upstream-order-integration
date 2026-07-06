"""翻译补丁 - 修正术语为中国进销存习惯用法"""

import frappe


@frappe.whitelist(allow_guest=True)
def apply_translation_patch():
    """应用翻译补丁，将 ERPNext 术语改为中国进销存习惯用法

    Returns:
        dict: 更新结果摘要
    """
    lang = "zh"
    result = {
        "updated": 0,
        "details": [],
        "test_results": {}
    }

    # 核心术语替换映射
    replacements = [
        ("销售发票", "销售出库单"),
        ("销售出库", "发货单"),
        ("采购发票", "采购入库单"),
        ("收付款凭证", "收付款单"),
    ]

    for old_text, new_text in replacements:
        # 查找匹配的翻译
        records = frappe.db.sql("""
            SELECT name, source_text, translated_text
            FROM `tabTranslation`
            WHERE language = %s
            AND translated_text LIKE %s
        """, (lang, f"%{old_text}%"), as_dict=True)

        count = 0
        for row in records:
            new_translated = row.translated_text.replace(old_text, new_text)
            if new_translated != row.translated_text:
                frappe.db.sql("""
                    UPDATE `tabTranslation`
                    SET translated_text = %s
                    WHERE name = %s
                """, (new_translated, row.name))
                count += 1

        result["details"].append({
            "old": old_text,
            "new": new_text,
            "count": count
        })
        result["updated"] += count

    frappe.db.commit()

    # 清除翻译缓存
    from frappe.translate import MERGED_TRANSLATION_KEY, USER_TRANSLATION_KEY
    frappe.cache().delete(MERGED_TRANSLATION_KEY)
    frappe.cache().delete(USER_TRANSLATION_KEY)

    if hasattr(frappe.local, "lang_full_dict"):
        delattr(frappe.local, "lang_full_dict")

    # 验证结果
    test_terms = [
        "Sales Invoice",
        "Sales Invoice Item",
        "Delivery Note",
        "Purchase Invoice",
        "Payment Entry",
        "Create Sales Invoice",
    ]
    for term in test_terms:
        result["test_results"][term] = frappe._(term)

    return result
