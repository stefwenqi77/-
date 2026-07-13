# V3 Multitable Business Design

## Goal

Upgrade the product QA project from single-table product lookup to a richer business query prototype that supports historical sales and inventory status.

## Scope

V3 first layer adds `sales_report` and `inventory` tables, deterministic seed data, safe template-based multitable SQL generation, and a Streamlit section for multitable query demonstrations. It does not require a large-model API.

## New Tables

- `sales_report`: product table name, product model, month, sales volume, and sales amount.
- `inventory`: product table name, product model, warehouse, stock, and restock status.

## New Query Types

- Recent sales rank: "最近一个月销量最高的手机是哪款？"
- Inventory filter: "哪些耳机库存低于 10 件？"
- Restock list: "哪些商品需要补货？"
- Brand sales sum: "华为商品总销量是多少？"
- Hot but low stock: "哪些手机销量高但库存不足？"

## UI

The Streamlit page adds a "多表查询演示" area with sample questions and keeps the SQL/result/answer display unchanged.

## Testing

Tests verify that the two new tables are created and seeded, and that each new query type returns safe SELECT SQL and non-empty expected results.
