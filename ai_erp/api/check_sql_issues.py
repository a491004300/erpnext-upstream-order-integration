"""检查所有工具文件中的SQL函数字符串问题"""

import os
import re


def check_sql_functions():
    """检查所有Python文件中的SQL函数字符串"""
    base_path = "/home/frappe/frappe-bench/apps/ai_erp"
    issues = []
    
    # SQL函数模式：在字符串中出现的 SQL 函数调用
    patterns = [
        (r'["\']sum\(', 'sum() function in string'),
        (r'["\']count\(', 'count() function in string'),
        (r'["\']avg\(', 'avg() function in string'),
        (r'["\']max\(', 'max() function in string'),
        (r'["\']min\(', 'min() function in string'),
        (r'["\']distinct\(', 'distinct() function in string'),
    ]
    
    for root, dirs, files in os.walk(base_path):
        for file in files:
            if file.endswith('.py'):
                filepath = os.path.join(root, file)
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        lines = f.readlines()
                    
                    for i, line in enumerate(lines, 1):
                        for pattern, desc in patterns:
                            if re.search(pattern, line, re.IGNORECASE):
                                # 排除字典语法的情况，如 ("sum", "field")
                                if '("sum"' in line or "('sum'" in line:
                                    continue
                                if '("count"' in line or "('count'" in line:
                                    continue
                                issues.append({
                                    'file': filepath,
                                    'line': i,
                                    'content': line.strip(),
                                    'issue': desc
                                })
                except Exception as e:
                    pass
    
    if issues:
        print(f"发现 {len(issues)} 个潜在问题：\n")
        for issue in issues:
            print(f"  {issue['file']}:{issue['line']}")
            print(f"    {issue['content']}")
            print(f"    问题: {issue['issue']}")
            print()
    else:
        print("✅ 没有发现SQL函数字符串问题")
    
    return issues


if __name__ == "__main__":
    check_sql_functions()
