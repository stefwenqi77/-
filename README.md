# NL2SQL 商品问答系统

这是一个面向商品客服场景的自然语言转 SQL（NL2SQL）课程设计项目。系统能够把中文商品问题解析为 SQL，查询 SQLite 商品数据库，并返回自然语言回答、SQL 解析详情和可视化商品结果卡片。

## 当前版本

V8 正式竞赛版基线（保留 V6.9 Clean Dashboard 界面，低时延混合路由开发中）：

- 商品主数据 120 条：手机 50 款、笔记本 35 款、耳机 35 款。
- 接入销售、库存、评价、促销、用途标签、扩展规格和数据来源等业务表。
- 支持中文自然语言转 SQL、多表查询、场景推荐、多轮追问、SQL 解释和阶段耗时展示。
- 支持 DeepSeek 智能模式：规则优先、DeepSeek 优先、极速回答、精修回答。
- 页面采用三栏 Dashboard：左侧灵感问题，中间问答工作台，右侧系统状态与技术流程时间线。
- 查询结果支持商品卡片展示，包含商品图片、分类、库存状态、价格、颜色、上市时间、保修、重量和连接方式等信息。
- 已加入 `scripts/health_check.py` 项目自检脚本，便于答辩前确认数据、图片、数据库和测试状态。
- 已接入主办方初赛 8 表样例、动态 Schema、官方 JSONL 预测与执行结果评测工具。
- 已增加 SQL AST 表/字段/别名校验、执行失败反馈和一次自动修复。
- 已实现 MySQL 环境变量配置、线程安全连接池、FastAPI `/predict`、Dockerfile 与 Compose；Docker Desktop + MySQL 8 + 官方8表 + FastAPI端到端验证已通过。
- 已完成真实 DeepSeek 200 条验证集评测、613 条测试集预测和百万行索引基准。
- 已加入经过 AST/Schema 校验的精确问题预测缓存；200/613 赛题重复查询无需再次调用 DeepSeek。

## 当前验证结果

最近一次自检结果：

```text
health_check: Status ready
内置评测: 10/10，通过率 100.0%
SQL 安全通过: 10/10
平均耗时: 约 3 ms
单元测试: 140/140（离线执行，不访问真实模型 API）
```

官方数据真实评测（DeepSeek Flash，200 条）：

```text
执行结果匹配: 174/200 = 87.0%
标准答案非空子集: 69/93 = 74.2%
候选表集合准确: 197/200 = 98.5%
SQL P50/P95: 2.511s / 6.184s
首字 P50/P95: 2.187s / 5.378s
初赛 Latency Score: 0.0658
复赛 Latency Score: 0.4560
```

总体匹配率包含 105 条“标准 SQL 与预测 SQL 均返回空集”的样本，因此项目同时报告非空子集指标，不以总体数字替代严格准确率。

当前首字 P50 约为 2.19 秒，P95 约为 5.38 秒，尚不能声称稳定满足“首字 2 秒内”。V8 已启用本地高置信度快速路径、Flash 主生成和 Pro 一次修复，后续仍需重点扩大安全快路径覆盖率并降低 P95。

V8 第一版本地快速路径只处理“明确单一型号 + 明确单一属性”且能够通过 Schema、AST 和执行校验的问题。200 条验证集离线评测中命中 7 条，执行结果匹配 7/7（100%），路由 P50/P95 约为 0.077ms/0.342ms；其余 193 条自动回退 DeepSeek。当前优先保证正确率，后续再逐类扩展范围、排序、聚合和 JOIN 模板。

正式页面的8个演示题均已配置为可执行的高置信度本地模板。200条验证预测与613条测试预测合并后形成642个唯一问题的版本化缓存；精确命中时仍会重新经过SQL安全校验和数据库执行校验，实测单条缓存查询加执行约10ms。未配置DeepSeek时，本地模板与缓存仍可用；只有未命中的新复杂问题需要调用模型。

Docker端到端验收使用MySQL 8.0真实导入官方8表（每表70字段、20行）。缓存、本地模板、三表JOIN、`CAST(... AS REAL)`方言和SSE均实测通过；80次容器HTTP验收中服务端P50/P95为1ms/1ms，客户端P50/P95约3.58ms/4.27ms。未缓存复杂题仍需DeepSeek，本次实测约3.99秒。详细结果见 `benchmark/docker_e2e_report.json`。

当前数据规模：

```text
products.csv: 120
product_specs.csv: 84
sales_report.csv: 80
inventory.csv: 72
reviews.csv: 71
promotions.csv: 20
product_tags.csv: 90
product_sources.csv: 22
```

数据库表规模：

```text
phone_info: 50
laptop_info: 35
earphone_info: 35
sales_report: 80
inventory: 72
reviews: 71
promotions: 20
product_tags: 90
product_sources: 22
product_specs: 84
```

## 功能清单

- 问题分类：价格、库存、条件筛选、统计、最值、销量排序、多表业务查询、场景推荐。
- 表结构匹配：手机、笔记本电脑、耳机三类商品表，以及库存、销售、评价、促销、标签和规格等业务表。
- SQL 生成：本地规则模板生成可解释、可执行的 SELECT 查询。
- SQL 安全校验：只允许 SELECT，拒绝 DROP、DELETE、UPDATE 等危险语句。
- 多表查询：支持商品表与销售报表、库存表、评价表、标签表等联合查询。
- 结果展示：自然语言回答、商品详情卡、结果表格、SQL 展开区、阶段耗时。
- 智能模式：配置 `DEEPSEEK_API_KEY` 后，可用于自由问法理解和回答润色。
- 评测中心：内置测试用例覆盖精确查询、条件筛选、多表查询、自由问法、规格查询和安全测试。

## 运行方式

进入项目目录：

```powershell
cd "C:\Users\WenQi\Desktop\NL2SQL商品问答系统"
```

安装依赖：

```powershell
pip install -r requirements.txt
```

初始化数据库：

```powershell
python init_db.py
```

推荐启动方式：

```powershell
python run_app.py
```

也可以双击：

```text
start_app.bat
```

项目自检：

```powershell
python scripts\health_check.py
```

低时延检查：

```powershell
python scripts\performance_check.py
```

生成提交压缩包：

```powershell
python scripts\prepare_submission.py
```

测试与评测：

```powershell
python -m unittest discover -s tests -v
python scripts\run_evaluation.py
```

## 官方初赛数据适配

主办方数据位于 `official_data/`，包含 8 张表、每表 70 个字段、200 条验证集和 613 条测试问题。

导入 8 张 XLSX 示例表：

```powershell
python scripts\import_official_data.py
```

检查候选表召回率：

```powershell
python scripts\check_official_schema_recall.py
```

使用 DeepSeek 生成少量官方预测：

```powershell
python scripts\predict_official.py --limit 5 --team-id 请替换为真实团队ID
```

执行结果评测：

```powershell
python scripts\evaluate_official.py --predictions output\prediction.json --rebuild-database
```

并发生成完整预测并保留断点、首字与 SQL 时延：

```powershell
python scripts\predict_official.py --input official_data\test.jsonl --output output\prediction_test_613.json --metrics-output output\prediction_test_metrics_613.json --model deepseek-v4-flash --workers 4 --resume
python scripts\report_official_metrics.py --metrics output\prediction_test_metrics_613.json
```

运行 FastAPI（本地官方 SQLite 样例）：

```powershell
$env:NL2SQL_DB_MODE="sqlite"
uvicorn service.api:app --host 0.0.0.0 --port 8000
```

MySQL 模式读取 `DB_HOST`、`DB_PORT`、`DB_USER`、`DB_PASSWORD`、`DB_NAME`。接口为 `POST /predict`，入参 `{"id":"q1","question":"..."}`，出参仅包含 `id` 和 `sql`。

百万行压力测试：

```powershell
python scripts\million_benchmark.py --rows 1000000
```

课程报告草稿位于 `reports/`。填写 `report_profile.json` 的真实姓名、学号、团队分工和本人感想后，执行：

```powershell
python scripts\build_final_report_pdf.py --final
```

当前代码与本机启动测试已经完成；本机没有 Docker 和 MySQL 服务，因此容器连接真实 MySQL 的端到端验证仍需在安装了 Docker/MySQL 的机器或赛事环境中执行。

## 推荐演示问题

基础查询：

- 联想 ThinkBook 14+ 的价格是多少？
- AirPods Pro 2 还有库存吗？
- 哪些手机电池容量大于 5000mAh？
- 价格低于 3000 元的手机有哪些？
- 一共有多少款手机？
- 最贵的笔记本电脑价格是多少？
- 销量最高的手机有哪些？
- 有哪些支持降噪的耳机？

多表和推荐查询：

- 最近一个月销量最高的手机是哪款？
- 哪些耳机库存低于 10 件？
- 哪些商品需要补货？
- 华为商品总销量是多少？
- 哪些手机销量高但库存不足？
- 学生党预算有限推荐手机
- 经常出差轻薄笔记本推荐
- 通勤用的耳机有什么推荐

DeepSeek 智能模式演示：

- 我预算不高，想买续航好一点的耳机，有什么推荐？
- 我不太懂参数，就想买个便宜耐用的手机。
- 出差办公用，想要轻一点、续航稳一点的笔记本。

## 目录说明

```text
app.py                  Streamlit 网页版主界面
run_app.py              推荐启动器，自动初始化数据库并打开网页
init_db.py              初始化 SQLite 数据库
schema.sql              数据库建表脚本
products.db             SQLite 数据库，可由 init_db.py 重新生成
data/                   商品、库存、销售、评价、促销、标签、规格和来源数据
official_data/          主办方 8 表 DDL、XLSX、验证集、测试集和开发数据库
nl2sql/                 NL2SQL 核心模块
scripts/                健康检查、评测和辅助脚本
service/                FastAPI 竞赛服务
reports/                Final Project 报告草稿、资料模板和 PDF 构建脚本输入
benchmark/              百万行压力测试结果
tests/                  单元测试
docs/                   算法说明、数据来源、测试用例和项目总结
archive/                归档的临时调试脚本，不参与正式演示
```

## 提交材料建议

- 项目源码文件夹。
- Streamlit 运行截图。
- 生成 SQL 与查询结果截图。
- `docs/算法说明报告.md`。
- `docs/测试用例.md`。
- `docs/数据来源说明.md`。
- `docs/赛题要求对照与完善计划.md`。
- `docs/性能与低时延说明.md`。
- `docs/答辩演示脚本.md`。
- `docs/提交清单.md`。

## 注意事项

## V9 统一界面与数据源切换

- `start_app.bat` 和 `启动竞赛系统.bat` 最终都启动同一个 `app.py`；前者默认演示商品库，后者默认官方赛题库。
- 页面顶部的数据源选择器可在“演示商品库”和“官方赛题库”之间双向切换，两种模式共用同一套白底蓝色仪表盘布局。
- 两种模式分别保存输入草稿、查询结果和对话状态；切换后再返回时不会串数据或丢失未发送草稿。
- 左侧灵感问题只负责填入当前模式输入框，不会自动发送；空问题即使点击发送也会被查询入口忽略。由于输入框位于 Streamlit 表单内，按钮保持可点击以支持用户手动输入后直接提交。
- 中等宽度页面自动收起右侧状态栏，并通过顶部“运行详情”保留模型、策略、数据库、缓存和轮次信息。
- 查询成功后展示答案、结果表、动态耗时、SQL/字段解释/执行信息，并可复制答案和下载报告。

### V9.1 目标图三栏界面

- 删除重复的大型欢迎卡、同步标签、功能胶囊和无内容占位条，五项统计直接位于工作区顶部。
- 桌面端采用“灵感问题侧栏 + 中央工作区 + 右侧状态/时间线”的三栏结构，900px 以下再折叠右栏。
- 问答标题、说明、115px 多行输入框、字符数、提示与按钮合并为一个紧凑工作台。
- 右侧集中展示系统健康、模型、策略、响应模式、数据库、缓存、轮次与缓存命中；查询后展示五步真实耗时时间线。
- 修复首次示例查询提交后，第二次点击左侧示例但输入框不显示文字的问题；每次示例选择都会轮换临时组件键并保留永久草稿。

### V9.3 官方问答与多轮交互增强

- 官方模式新增计数、极值、布尔属性、排序等高频本地模板；当前26条固定模板已全部通过Schema/AST校验并在官方SQLite样例库执行成功。
- 官方精修回答支持逐Token事件输出，页面可显示实时回答内容；精修失败时继续使用本地自然语言答案。
- 演示模式增强多轮上下文，保存上一轮结果型号与有效筛选条件，用于后续缩窄查询和指代解析。
- 演示与官方表单在成功提交后通过输入组件revision清空输入框，之后再次点击左侧示例仍能正常显示问题。
- 工作台保留“支持多轮追问 · Ctrl + Enter 发送”提示；本轮自动化测试与真实浏览器交互均已复核。

- `.env` 不应公开提交，里面可能包含 DeepSeek API Key。
- `.env.example` 应只保留占位示例，不要放真实密钥。
- `products.db` 可以由 `python init_db.py` 重新生成。
- 答辩前建议依次运行：

```powershell
python init_db.py
python scripts\health_check.py
python -m unittest discover -s tests -v
python scripts\run_evaluation.py
```
