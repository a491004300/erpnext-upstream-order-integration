# ERPNext 自动上游销售单对接订单

基于 Frappe Custom App 架构，为 ERPNext 实现上游系统销售订单自动对接功能，支持经销商出库单自动推送至 ERPNext 创建采购订单，同时集成 AI 智能助手能力。

## 核心功能

### 📦 上游订单自动对接

| 功能 | 说明 |
|------|------|
| **自动轮询** | 15分钟定时轮询上游系统出库单视图 |
| **订单推送** | 自动推送出库单至 ERPNext 创建采购订单 |
| **客户映射** | 支持下游客户映射表（ZY运作专用单位→ERPNext客户） |
| **负数量过滤** | 自动跳过红冲/退货单 |
| **幂等性保证** | 通过上游订单号防止重复创建 |
| **自动提交** | 支持创建后自动提交采购订单 |

### 🔌 API 接口

| 接口 | 方法 | 说明 |
|------|------|------|
| `test_connection` | GET | 测试连接，验证API Key有效性 |
| `create_purchase_order` | POST | 创建采购订单（支持自动提交） |
| `query_order_status` | GET | 查询订单状态 |

**create_purchase_order 请求参数：**
```json
{
  "upstream_order_no": "CK26070140",
  "supplier_name": "上游供应商名称",
  "supplier_contact": "联系人",
  "supplier_phone": "联系电话",
  "order_date": "2026-07-03",
  "schedule_date": "2026-07-10",
  "items": [
    {
      "item_code": "32261",
      "item_name": "联想消费笔记本",
      "qty": 3,
      "rate": 10500,
      "warehouse": "原材料仓库"
    }
  ]
}
```

### 🤖 AI 智能助手

- **SSE 流式对话**：基于 DeepSeek 大模型，支持流式输出
- **多轮工具调用**：大模型自主调用业务工具完成复杂操作
- **长上下文记忆**：账号级持久化记忆，跨对话个性化服务
- **40+ 业务工具**：覆盖商品、客户、供应商、订单、库存、财务等领域

### 💰 自动开票系统

- **采购入库自动开票**：Purchase Receipt 提交后自动创建 Purchase Invoice
- **销售发货自动开票**：Delivery Note 提交后自动创建 Sales Invoice
- **幂等性保障**：防止重复创建发票

## 技术架构

```
┌──────────────────────────────────────────────────────────────────┐
│                       上游系统（经销商）                           │
│                  VD_CkdT 出库单视图                               │
└───────────────────────────┬──────────────────────────────────────┘
                            │ HTTP POST (15分钟轮询)
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│                    upstream_api.py (API层)                        │
│   API Key验证 → 幂等检查 → 数据处理 → 服务调用                     │
└───────────────────────────┬──────────────────────────────────────┘
                            │
                            ▼
┌──────────────────────────────────────────────────────────────────┐
│                  upstream_service.py (业务逻辑层)                  │
│   create_supplier → create_item → create_and_submit_purchase_order│
└───────────────────────────┬──────────────────────────────────────┘
                            │
              ┌─────────────┴─────────────┐
              ▼                           ▼
┌─────────────────────┐      ┌─────────────────────┐
│  supplier_tools.py  │      │  purchase_order_tools.py │
│  (供应商创建)       │      │  (采购订单创建/提交) │
└─────────────────────┘      └─────────────────────┘
```

## 目录结构

```
ai_erp/
├── ai_erp/                          # Frappe 应用主包
│   ├── hooks.py                     # 应用钩子配置
│   ├── ai/                          # AI 核心模块
│   │   ├── agent.py                 # AI 代理
│   │   ├── llm_service.py           # 大模型服务（DeepSeek）
│   │   ├── stream_chat.py           # 流式对话
│   │   ├── context_manager.py       # 上下文管理
│   │   ├── memory_manager.py        # 记忆管理
│   │   ├── tool_registry.py         # 工具注册
│   │   ├── tool_executor.py         # 工具执行
│   │   ├── prompt_templates.py      # 提示词模板
│   │   └── auto_invoicing.py        # 自动开票
│   ├── ai_core/doctype/             # DocType 定义
│   │   ├── upstream_api_key/        # API Key 管理
│   │   ├── upstream_order_map/      # 订单幂等映射
│   │   ├── api_access_log/          # API 访问日志
│   │   └── ...                      # 其他 AI 相关 DocType
│   ├── api/                         # API 接口
│   │   ├── upstream_api.py          # 上游对接 API（核心）
│   │   ├── stream_chat.py           # AI 对话 API
│   │   ├── diag.py                  # 诊断 API
│   │   └── ...
│   ├── services/                    # 服务层
│   │   └── upstream_service.py      # 上游订单处理服务
│   ├── tools/                       # 业务工具
│   │   ├── purchase_order_tools.py  # 采购订单工具
│   │   ├── supplier_tools.py        # 供应商工具
│   │   ├── item_tools.py           # 商品工具
│   │   └── ...
│   ├── www/                         # Web 页面
│   │   └── ai_chat.html             # AI 对话页面
│   └── install/                     # 安装脚本
│       └── after_install.py         # 安装后初始化
└── README.md
```

## 安装与配置

### 前置要求

- ERPNext / Frappe Framework (v14+)
- Python 3.10+
- DeepSeek API Key（AI 功能）

### 安装步骤

1. **将应用放入 Frappe apps 目录**

```bash
cd /path/to/frappe-bench/apps
git clone https://github.com/a491004300/erpnext-upstream-order-integration.git ai_erp
```

2. **安装应用**

```bash
bench --site your-site install-app ai_erp
```

3. **配置 API Key**

在 ERPNext 后台创建 `Upstream API Key` 记录：
- **name**: TEST-UPSTREAM-001
- **api_key**: uk_test_upstream_001
- **is_enabled**: ✅
- **auto_submit**: ✅（创建后自动提交）

4. **配置 AI（可选）**

在 `AI ERP Settings` 中配置 DeepSeek API：
- API Key
- Model: `deepseek-chat`
- Base URL: `https://api.deepseek.com/v1`

### API 调用示例

**测试连接：**
```bash
curl -X GET "https://your-site/api/method/ai_erp.api.upstream_api.test_connection" \
  -H "Authorization: Bearer uk_test_upstream_001"
```

**创建采购订单：**
```bash
curl -X POST "https://your-site/api/method/ai_erp.api.upstream_api.create_purchase_order" \
  -H "Authorization: Bearer uk_test_upstream_001" \
  -H "Content-Type: application/json" \
  -d '{
    "upstream_order_no": "CK26070140",
    "supplier_name": "上游供应商",
    "items": [
      {"item_code": "32261", "item_name": "商品名称", "qty": 3, "rate": 1000}
    ]
  }'
```

## 核心设计

### 幂等性设计

通过 `Upstream Order Map` 记录上游订单号与 ERPNext 采购订单的映射关系，确保同一订单只创建一次。

### 自动开票机制

- Purchase Receipt `after_submit` → 自动创建 Purchase Invoice
- Delivery Note `after_submit` → 自动创建 Sales Invoice
- 通过查询关联字段确保幂等性，避免重复开票

### 错误处理

- 推送失败时记录详细日志（`frappe.log_error`）
- 不阻塞原文档提交流程
- 建议上游系统在推送失败时不更新 `last_ck_time`，以便后续重试

## 运维指南

### 常见问题

**Q: 推送订单返回 417 错误**

A: 通常是 `purchase_order_tools.py` 缺少 `create_supplier` 或 `create_and_submit_purchase_order` 函数，需确保这两个函数存在。

**Q: 订单推送后库存未更新**

A: 确保 `auto_submit=true`，采购订单创建后会自动提交，库存更新需后续创建 Purchase Receipt。

**Q: 商品编码被拼接了名称**

A: 创建 Item 时 `item_code` 应直接使用上游传入的值，不要拼接 `item_name`。

### 日志查看

```bash
# 查看 API 访问日志
bench --site your-site execute "frappe.get_all('API Access Log')"

# 查看错误日志
bench --site your-site execute "frappe.get_all('AI Error Log')"
```

### 缓存清理

```bash
bench --site your-site clear-cache
kill -HUP 1  # 重启 gunicorn
```

## 技术要点

- **API Key 验证**：使用 `Authorization: Bearer <api_key>` 格式
- **允许匿名访问**：`@frappe.whitelist(allow_guest=True)`
- **JSON 序列化**：`json.dumps(data, default=str)` 处理日期和 Decimal
- **SSE 流式输出**：基于 `werkzeug.wrappers.Response` + generator
- **Nginx 配置**：需设置 `proxy_buffering off` 和 `proxy_read_timeout 3600s`

## License

MIT

## 相关链接

- [GitHub 仓库](https://github.com/a491004300/erpnext-upstream-order-integration)
- [Frappe Framework 文档](https://frappeframework.com/docs)
- [ERPNext 文档](https://docs.erpnext.com)
- [DeepSeek API 文档](https://platform.deepseek.com/api-docs)