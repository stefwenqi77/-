# 主办方初赛数据

本目录来自主办方提供的数据目录：

`C:\Users\WenQi\Desktop\82309b610b6d46cea48357e6d42646d6`

文件内容保持不变，文件名统一为稳定的英文路径，避免 Windows 中文压缩包文件名乱码。

## 文件说明

- `ddl.sql`：8 张业务表的 DDL，每张表 70 个字段。
- `xlsx/`：8 张表的前 20 行示例数据。
- `validation.jsonl`：200 条带标准 SQL 的验证集。
- `test.jsonl`：613 条测试问题。
- `submission_example.json`：初赛预测结果示例。
- `source_readme.md`：主办方原始说明。

## 使用方式

安装依赖：

```powershell
python -m pip install -r requirements.txt
```

导入开发用 SQLite 数据库：

```powershell
python scripts\import_official_data.py
```

检查验证集候选表召回率：

```powershell
python scripts\check_official_schema_recall.py
```

生成少量测试预测：

```powershell
python scripts\predict_official.py --limit 5 --team-id 请替换为真实团队ID
```

评测预测文件：

```powershell
python scripts\evaluate_official.py --predictions output\prediction.json --rebuild-database
```

注意：官方 XLSX 只有前 20 行，用于开发和 SQL 可执行性验证，不能替代主办方完整评测数据库。
