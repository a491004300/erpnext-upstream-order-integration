# ERPNext 上游订单对接服务

基于 Frappe Custom App 架构，为 ERPNext 提供标准化的上游订单对接 API 接口与映射服务。上游系统（经销商/供应商的 ERP、WMS、进销存等）通过 HTTP API 将出库单、退货单等业务单据推送至本系统，本系统自动在 ERPNext 中创建对应的采购订单、采购退货单，并维护订单映射关系，确保上下游对账清晰一致。

## 系统定位

```
┌─────────────────────────────────────────────────────────────┐
│                    上游系统（多样化）                         │
│    经销商ERP / 供应商WMS / 进销存系统 / 其他业务系统          │
│    （由上游自行开发轮询、推送逻辑，与本系统无关）              │
└──────────────────────────┬──────────────────────────────────┘
                           │ HTTP API 调用
                           │ （上游主动推送）
                           ▼
┌─────────────────────────────────────────────────────────────┐
│               本系统（ERPNext 对接服务）                      │
│                                                             │
│  ┌─────────────┐  ┌──────────────┐  ┌────────────────────┐ │
│  │ API Key 认证 │→│ 订单映射管理  │→│ ERPNext 单据创建    │ │
│  │             │  │              │  │                    │ │
│  │ 验证上游身份 │  │ 上游单号↔PO  │  │ 采购订单/退货单     │ │
│  │             │  │ 幂等性保障   │  │ 供应商/商品自动创建 │ │
│  └─────────────┘  └──────────────┘  └────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                    ERPNext 业务系统                          │
│            采购订单 / 采购退货 / 库存 / 财务                  │
└─────────────────────────────────────────────────────────────┘
```

**本系统职责：**
- 提供标准化 API 接口，接收上游推送的订单数据
- 通过 API Key 认证上游系统身份
- 维护上游订单号 ↔ ERPNext 采购订单号的映射关系
- 自动创建供应商、商品等基础数据
- 在 ERPNext 中创建采购订单或采购退货单
- 保证幂等性，同一上游订单号不会重复创建

**本系统不负责：**
- 上游系统的轮询调度（由上游自行实现）
- 上游出库单视图的查询（由上游自行维护）
- 推送失败后的重试逻辑（由上游自行处理）

---

## 上游对接指南

### 1. 获取 API Key

上游系统对接前，需由 ERPNext 管理员在系统中创建 API Key：

**操作路径：** ERPNext 后台 → 搜索 "Upstream API Key" → 新建

**字段说明：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| API Key | Data | ✅ | 上游系统调用接口时使用的密钥，需保证唯一性，建议格式：`uk_{上游标识}_{随机串}` |
| 上游名称 | Data | - | 标识上游系统名称，如"XX经销商ERP" |
| 默认供应商名称 | Data | - | 未传入 supplier_name 时使用的默认供应商 |
| 默认商品分组 | Data | - | 新商品创建时的默认分组，如"外购商品" |
| 默认库存单位 | Data | - | 默认计量单位，如"件"、"个" |
| 自动提交 | Check | - | 是否在创建采购订单后自动提交（默认开启） |
| 启用 | Check | - | 是否启用此 API Key（默认开启） |

**示例：**
```
API Key: uk_distributor_001
上游名称: XX经销商
默认供应商名称: XX经销商
默认商品分组: 外购商品
默认库存单位: 件
自动提交: ✅
启用: ✅
```

创建完成后，将 API Key 提供给上游系统开发者。

### 2. API 接口说明

#### 2.1 认证方式

所有接口通过 HTTP Header 传递 API Key：

```
X-API-Key: uk_distributor_001
```

或使用 Bearer Token 格式：

```
X-Authorization: Bearer uk_distributor_001
```

#### 2.2 测试连接

验证 API Key 是否有效。

```
GET /api/method/ai_erp.api.upstream_api.test_connection
Header: X-API-Key: uk_distributor_001
```

**成功响应：**
```json
{
  "success": true,
  "data": {
    "status": "connected",
    "message": "API 连接正常",
    "upstream_name": "XX经销商",
    "auto_submit": 1
  }
}
```

#### 2.3 创建采购订单

接收上游出库单数据，在 ERPNext 中创建采购订单。

```
POST /api/method/ai_erp.api.upstream_api.create_purchase_order
Header: X-API-Key: uk_distributor_001
Content-Type: application/json
```

**请求参数：**

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| upstream_order_no | String | ✅ | 上游订单号（用于幂等性判断，同一订单号不会重复创建） |
| supplier_name | String | ✅ | 供应商名称（不存在时自动创建） |
| supplier_contact | String | - | 供应商联系人 |
| supplier_phone | String | - | 供应商联系电话 |
| order_date | String | - | 订单日期（YYYY-MM-DD） |
| schedule_date | String | - | 预计交货日期（YYYY-MM-DD） |
| remarks | String | - | 备注 |
| items | Array | ✅ | 商品明细列表 |
| items[].item_code | String | ✅ | 商品编码（直接使用上游编码，不拼接名称） |
| items[].item_name | String | ✅ | 商品名称 |
| items[].qty | Number | ✅ | 数量（**支持负数，负数表示退货**） |
| items[].rate | Number | - | 单价 |
| items[].warehouse | String | - | 入库仓库 |
| items[].item_group | String | - | 商品分组 |
| items[].uom | String | - | 计量单位 |
| items[].description | String | - | 商品描述 |

**请求示例：**

```json
{
  "upstream_order_no": "CK26070140",
  "supplier_name": "XX经销商",
  "supplier_contact": "张三",
  "supplier_phone": "13800138000",
  "order_date": "2026-07-03",
  "items": [
    {
      "item_code": "32261",
      "item_name": "联想消费笔记本",
      "qty": 3,
      "rate": 10500
    },
    {
      "item_code": "32262",
      "item_name": "无线鼠标",
      "qty": 10,
      "rate": 50
    }
  ]
}
```

**成功响应：**
```json
{
  "success": true,
  "data": {
    "is_new": true,
    "purchase_order": "PUR-ORD-2026-00015",
    "upstream_order_no": "CK26070140",
    "status": "Submitted",
    "supplier": "XX经销商",
    "supplier_is_new": true,
    "total_qty": 13,
    "grand_total": 32000,
    "items_created": 2,
    "items": [...]
  }
}
```

**幂等响应（同一订单号重复推送）：**
```json
{
  "success": true,
  "data": {
    "is_new": false,
    "purchase_order": "PUR-ORD-2026-00015",
    "upstream_order_no": "CK26070140",
    "message": "订单已存在，返回已有订单 PUR-ORD-2026-00015"
  }
}
```

#### 2.4 查询订单状态

```
GET /api/method/ai_erp.api.upstream_api.query_order_status?upstream_order_no=CK26070140
Header: X-API-Key: uk_distributor_001
```

**响应：**
```json
{
  "success": true,
  "data": {
    "is_new": false,
    "purchase_order": "PUR-ORD-2026-00015",
    "upstream_order_no": "CK26070140",
    "status": "Submitted",
    "supplier": "XX经销商",
    "total_amount": 32000,
    "item_count": 2
  }
}
```

### 3. 退货单处理

**本系统支持退货单推送，确保上下游单据完整一致。**

上游销售退货单 → 本系统创建 ERPNext 采购退货单（负数量）

**退货单请求示例：**

```json
{
  "upstream_order_no": "TH26070140",
  "supplier_name": "XX经销商",
  "order_date": "2026-07-05",
  "items": [
    {
      "item_code": "32261",
      "item_name": "联想消费笔记本",
      "qty": -1,
      "rate": 10500
    }
  ]
}
```

> **注意：** 退货单的 `qty` 为负数，表示退货。上游系统不应跳过退货单，需正常推送以确保上下游对账一致。

### 4. 错误处理

#### 错误响应格式

```json
{
  "success": false,
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "参数校验失败",
    "details": [
      {"field": "upstream_order_no", "message": "上游订单号不能为空"}
    ]
  }
}
```

#### 错误码说明

| 错误码 | HTTP状态码 | 说明 |
|--------|-----------|------|
| AUTH_FAILED | 401 | API Key 无效或已禁用 |
| VALIDATION_ERROR | 400 | 请求参数校验失败 |
| NOT_FOUND | 404 | 订单未找到（查询时） |
| INTERNAL_ERROR | 500 | 服务器内部错误 |

#### 推送失败处理建议

上游系统推送失败时，建议：
1. **不要更新最后检查时间戳**，以便下次轮询时重新推送
2. 记录失败原因，根据错误码决定重试策略
3. `AUTH_FAILED` 需联系 ERPNext 管理员确认 API Key
4. `VALIDATION_ERROR` 需修正请求参数后重试
5. `INTERNAL_ERROR` 可间隔后重试

### 5. 对接流程总结

```
上游系统开发者                          ERPNext 管理员
    │                                        │
    │                                        │ 1. 安装 ai_erp 应用
    │                                        │ 2. 创建 Upstream API Key
    │  ← 获取 API Key ────────────────────── │
    │                                        │
    │ 3. 开发推送逻辑                         │
    │    - 轮询出库单视图                      │
    │    - 组装请求参数                        │
    │    - 调用 create_purchase_order         │
    │    - 处理响应/重试                       │
    │                                        │
    │ 4. 测试连接 (test_connection)           │
    │                                        │
    │ 5. 推送订单 ─────────────────────────→  │ 系统自动:
    │                                        │ - 验证 API Key
    │                                        │ - 创建/获取供应商
    │                                        │ - 创建/获取商品
    │                                        │ - 创建采购订单
    │                                        │ - 记录映射关系
    │  ← 返回采购订单号 ────────────────────  │
    │                                        │
    │ 6. 查询订单状态 (query_order_status)    │
```

---

## 映射机制说明

### Upstream API Key（上游密钥表）

每个上游系统分配一个 API Key，关联以下配置：

| 字段 | 作用 |
|------|------|
| api_key | 上游调用接口的认证密钥 |
| upstream_name | 上游系统标识名称 |
| supplier_name | 默认供应商（未传入时使用） |
| default_item_group | 新商品默认分组 |
| default_uom | 默认计量单位 |
| auto_submit | 是否自动提交采购订单 |

### Upstream Order Map（订单映射表）

记录每个上游订单与 ERPNext 采购订单的对应关系：

| 字段 | 作用 |
|------|------|
| api_key | 关联的 API Key（标识哪个上游系统） |
| upstream_order_no | 上游订单号 |
| purchase_order | ERPNext 采购订单号 |
| supplier | 供应商名称 |
| status | 订单状态 |
| total_amount | 总金额 |
| item_count | 商品数量 |
| upstream_data | 上游原始请求数据（JSON） |

**幂等性保障：** 同一 `api_key` + `upstream_order_no` 组合只会创建一次采购订单，重复推送返回已有订单信息。

### API Access Log（访问日志）

记录每次 API 调用的详细信息：请求时间、IP、耗时、请求/响应数据、成功/失败状态等，用于排查对接问题。

---

## 安装与配置

### 前置要求

- ERPNext / Frappe Framework (v14+)
- Python 3.10+

### 安装步骤

```bash
# 1. 将应用放入 Frappe apps 目录
cd /path/to/frappe-bench/apps
git clone https://github.com/a491004300/erpnext-upstream-order-integration.git ai_erp

# 2. 安装应用
bench --site your-site install-app ai_erp

# 3. 清除缓存
bench --site your-site clear-cache
```

### 配置 API Key

安装完成后，为每个上游系统创建 API Key：

1. 登录 ERPNext 后台
2. 搜索 "Upstream API Key List"
3. 点击 "Add Upstream API Key"
4. 填写 API Key、上游名称、默认供应商等
5. 保存并启用

将 API Key 提供给上游系统开发者即可开始对接。

### Nginx 配置（如需反向代理）

```nginx
location /api/method/ai_erp.api.upstream_api {
    proxy_pass http://frappe-bench;
    proxy_set_header X-API-Key $http_x_api_key;
    proxy_set_header X-Authorization $http_x_authorization;
    proxy_read_timeout 300s;
}
```

---

## 目录结构

```
ai_erp/
├── ai_erp/
│   ├── hooks.py                     # 应用钩子配置
│   ├── api/
│   │   └── upstream_api.py          # 上游对接 API 接口（核心）
│   ├── services/
│   │   └── upstream_service.py      # 业务逻辑层（认证、幂等、订单处理）
│   ├── tools/
│   │   ├── purchase_order_tools.py  # 采购订单工具（创建供应商、创建/提交订单）
│   │   └── item_tools.py            # 商品工具
│   ├── ai_core/doctype/
│   │   ├── upstream_api_key/        # API Key 管理 DocType
│   │   ├── upstream_order_map/      # 订单映射 DocType
│   │   └── api_access_log/          # 访问日志 DocType
│   └── install/
│       └── after_install.py         # 安装后初始化
└── README.md
```

---

## 运维指南

### 查看对接日志

```bash
# 查看 API 访问日志
bench --site your-site execute "frappe.get_all" --args='["API Access Log"]' --kwargs='{"fields":["name","upstream_name","endpoint","is_success","creation"],"order_by":"creation desc","limit":20}'

# 查看订单映射
bench --site your-site execute "frappe.get_all" --args='["Upstream Order Map"]' --kwargs='{"fields":["*"],"order_by":"creation desc","limit":20}'
```

### 排查推送失败

1. 查看 API Access Log 中 `is_success=0` 的记录
2. 查看 `error_message` 字段获取失败原因
3. 查看 ERPNext Error Log：`bench --site your-site execute "frappe.get_all" --args='["Error Log"]' --kwargs='{"fields":["name","method","error"],"order_by":"creation desc","limit":10}'`

### 常见问题

**Q: 推送返回 417 错误**

A: 通常是 `purchase_order_tools.py` 中缺少 `create_supplier` 或 `create_and_submit_purchase_order` 函数，需确保代码完整。

**Q: 商品编码被拼接了名称**

A: 创建 Item 时 `item_code` 应直接使用上游传入的值，不要拼接 `item_name`。

**Q: 推送失败后订单被跳过**

A: 这是上游系统的轮询时间戳更新逻辑问题。建议上游在推送失败时不更新时间戳，以便下次重试。

---

## 技术要点

- **API Key 认证**：使用 `X-API-Key` Header，支持 `@frappe.whitelist(allow_guest=True)` 匿名访问
- **幂等性设计**：`api_key` + `upstream_order_no` 唯一组合，防止重复创建
- **JSON 序列化**：`json.dumps(data, default=str)` 处理日期和 Decimal 类型
- **自动创建基础数据**：供应商、商品不存在时自动创建
- **全单据支持**：正常出库单（正数）和退货单（负数）均支持推送

## License

MIT

## 相关链接

- [GitHub 仓库](https://github.com/a491004300/erpnext-upstream-order-integration)
- [Frappe Framework 文档](https://frappeframework.com/docs)
- [ERPNext 文档](https://docs.erpnext.com)