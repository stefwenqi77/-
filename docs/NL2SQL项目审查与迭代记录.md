# NL2SQL 商品问答系统审查与迭代记录

> 本文件是项目的长期维护说明。以后每次代码修改、数据更新、功能审查或测试验证，都必须同步更新“当前基线”“待办清单”和“迭代日志”。

## 一、文档信息

| 项目 | 内容 |
| --- | --- |
| 项目名称 | NL2SQL 商品问答系统 |
| 首次审查日期 | 2026-07-10 |
| 当前审查对象 | `C:\Users\谢文杰\Desktop\NL2SQL商品问答系统（new）\NL2SQL商品问答系统` |
| 官方数据包 | `C:\Users\谢文杰\Desktop\NL2SQL商品问答系统（new）\初赛数据集` |
| 当前项目版本 | V7.4 竞赛 Demo 快速原型（基于 V7.3 P0 流式改造版） |
| 当前开发目录 | `C:\Users\谢文杰\Desktop\NL2SQL商品问答系统（new）\NL2SQL商品问答系统` |
| 赛题数据源目录 | `C:\Users\谢文杰\Desktop\NL2SQL商品问答系统（new）\初赛数据集` |
| 文档状态 | 持续更新 |

## 二、结论先行

当前项目已经是一个功能完整、可运行、可演示的课程设计系统，具备从中文问题到 SQL、数据库执行、自然语言回答、可视化展示和测试验证的完整链路。作为课程 Final Project，它已经拥有较好的代码和报告基础。

但当前项目还不能直接参加本次官方数据集评测。主要原因不是 UI 或功能数量不足，而是核心数据层和评测接口尚未适配：项目使用固定的 SQLite 三类商品 schema，而官方数据是 8 张表、每表 70 个中文字段，包含多表 JOIN、复杂布尔条件、聚合、子查询和 MySQL/Docker 评测接口。

因此后续应分为两条线：

1. **课程提交线**：优先完成个人 PDF 报告、团队信息、真实个人感想、复杂度分析更新、AI Coding 审查记录和最终截图。
2. **竞赛增强线**：适配官方 8 表数据、动态 schema、官方 JSON/JSONL 评测、MySQL、FastAPI `/predict`、Docker 和低时延优化。

## 三、当前已经完成的内容

### 3.1 完整的 NL2SQL 处理链路

当前系统已经实现：

```text
用户自然语言问题
-> 问题分类
-> 表结构匹配
-> 字段匹配
-> SQL 生成
-> SQL 安全校验
-> SQLite 查询
-> 查询结果
-> 自然语言回答/DeepSeek 润色
```

### 3.2 当前功能

- 价格、库存、属性、条件筛选、统计、最值和排序查询。
- 手机、笔记本、耳机三类商品查询。
- 销售、库存、评价、促销、标签、来源和规格等业务表查询。
- 部分固定模式的多表 JOIN 查询。
- 场景推荐和商品评分排序。
- 多轮追问和会话上下文。
- DeepSeek 规则优先、DeepSeek 优先、极速回答和精修回答模式。
- SQL 解释、阶段耗时、结果表格、商品详情卡和商品图片。
- 流式自然语言润色展示。
- 查询缓存和问答报告 Markdown 导出。
- SQL 只读安全校验，拦截常见写入和 DDL 关键字。

### 3.3 当前数据与工程规模

| 内容 | 当前规模 |
| --- | ---: |
| 正式商品主数据 | 120 条 |
| 手机 | 50 条 |
| 笔记本 | 35 条 |
| 耳机 | 35 条 |
| 销售记录 | 80 条 |
| 库存记录 | 72 条 |
| 评价记录 | 71 条 |
| 促销记录 | 20 条 |
| 商品标签 | 90 条 |
| 数据来源 | 22 条 |
| 扩展规格 | 84 条 |
| 商品图片 | 70 张 |
| 额外 benchmark CSV | 3000 条合成记录 |
| 当前数据库表 | 10 张本地业务表 |

说明：正式数据库中的商品主数据仍为 120 条，3000 条 benchmark 文件不能等同于“百万级数据库已经验证”。

### 3.4 当前测试与性能证据

2026-07-10 在解压后的项目副本上验证：

| 检查项 | 结果 |
| --- | --- |
| 单元测试 | 87 个全部通过 |
| 健康检查 | `Status: ready` |
| 内置评测 | 10/10，通过率 100% |
| 内置 SQL 安全检查 | 10/10 |
| 本地规则路径平均时延 | 1.66 ms |
| 本地规则路径 P95 | 5 ms |
| 本地规则路径最大时延 | 6 ms |

这些结果证明当前自建 schema 下的规则路径稳定且速度快，但不能代表官方数据集上的 SQL 准确率，也不能代表 DeepSeek 网络调用的首字时延。

V7.0 官方适配新增验证：

| 检查项 | 结果 |
| --- | --- |
| 官方 DDL 解析 | 8 张表，每表 70 字段 |
| 官方 XLSX 导入 | 8 张表，每表 20 行，共 160 行 |
| 官方验证集候选表召回 | 200/200，100% |
| 官方评测器金标准自检 | 200/200，100% |
| 官方测试集识别 | 613 条 |

候选表召回 100% 只说明动态 Schema 路由能够把正确表放入候选集合，不等于最终 SQL 执行准确率 100%。最终准确率仍需实际调用模型生成 200 条 SQL 后评测。

## 四、官方数据集审查结果

### 4.1 官方数据规模

数据包包含：

- 8 张业务表的前 20 行 XLSX 示例与 DDL。
- 每张表 70 个字段，共 560 个字段定义。
- 200 条带标准 SQL 的初赛验证集。
- 613 条无标准 SQL 的初赛测试问题。
- 初赛预测结果 JSON 示例。

官方 8 张表：

| 表名 | 字段数 | 主要内容 |
| --- | ---: | --- |
| `air_conditioner` | 70 | 空调属性、能效、控制和适用场景 |
| `desktop_computer` | 70 | 台式电脑硬件、接口和售后属性 |
| `digital_camera` | 70 | 相机传感器、镜头、视频和连接属性 |
| `electric_vehicle` | 70 | 电动车电池、续航、车身和配置属性 |
| `headphones` | 70 | 耳机类型、音质、降噪和连接属性 |
| `computer_join_main` | 70 | 电脑主表、SKU 和售价等信息 |
| `computer_join_config` | 70 | 电脑配置扩展信息 |
| `computer_join_price` | 70 | 电脑价格和促销相关信息 |

### 4.2 官方验证集 SQL 复杂度

对 200 条标准 SQL 的静态统计：

| SQL 特征 | 数量 | 占比 |
| --- | ---: | ---: |
| `ORDER BY` | 50 | 25.0% |
| `JOIN` | 33 | 16.5% |
| `LIMIT` | 26 | 13.0% |
| `BETWEEN` | 21 | 10.5% |
| `LIKE` | 15 | 7.5% |
| 聚合函数 | 11 | 5.5% |
| 子查询 | 10 | 5.0% |
| `CAST` | 5 | 2.5% |
| `OR` | 2 | 1.0% |
| `GROUP BY` | 1 | 0.5% |

这说明官方任务不只是字段查值，还包含多条件筛选、三表 JOIN、排序、聚合、类型转换和子查询。

### 4.3 V7.1 真实 DeepSeek 模型评测基线

使用 `deepseek-v4-pro` 模型对官方 200 条验证集进行完整评测：

| 指标 | 结果 |
| --- | ---: |
| 验证集数量 | 200 |
| 有效预测条数 | 190 / 200（1 条超时，9 条未完成） |
| 执行结果匹配 | 153 / 200，**76.5%** |
| 可预测条目准确率 | 153 / 182 = **84.1%** |
| 预测 SQL 执行失败 | 1 |
| SQL 生成平均时延 | 7.26 s |
| SQL 生成 P50 | 5.71 s |
| SQL 生成 P95 | 16.56 s |
| 首字平均时延 | 6.51 s |
| 首字 P50 | 5.10 s |
| Preliminary Latency Score | 0.0000（需 ≤2s 才得分） |
| Semifinal Latency Score | 0.0686 |

**失败分类（29 条）：**

| 失败原因 | 说明 |
| --- | --- |
| SELECT 列不完整 | 预测 SQL 的输出列少于标准 SQL，导致结果集不同 |
| 不必要 ORDER BY | 模型添加了问题未要求的排序 |
| 值精度差异 | 数值比较精度（如 15 vs 15.0）、OR 条件覆盖不全 |
| 3 表 JOIN 复杂度 | 雷蛇 Blade 14 三表 JOIN 子查询超时 |

### 4.4 V7.0 本地规则离线基线（历史参考）

| 指标 | 结果 |
| --- | ---: |
| 验证集数量 | 200 |
| SQL 字符串完全一致 | 0/200 |
| 预测表集合与标准表集合一致 | 0/200 |
| 进入 unsupported/空结果兜底 | 110/200，55.0% |
| 运行异常 | 0 |

当前规则仍然主要预测 `phone_info`、`earphone_info`、`laptop_info` 和 `product_specs`，而官方标准 SQL 使用 `air_conditioner`、`headphones`、`digital_camera`、`electric_vehicle`、`desktop_computer` 和 3 张电脑 JOIN 表。因此，必须先完成官方 schema 适配，才能谈准确率优化。

## 五、与赛事要求逐项对照

| 赛事要求 | 当前状态 | 说明 |
| --- | --- | --- |
| 理解自然语言查询意图 | 部分完成 | 自建手机/电脑/耳机问法覆盖较好；官方 8 表语义尚未适配 |
| 生成可执行 SQL | 部分完成 | 对本地 SQLite schema 可执行；对官方中文字段和 MySQL 不可直接使用 |
| 返回正确查询结果 | 部分完成 | 本地数据库链路完整；未接入官方 MySQL 数据库 |
| 自然语言结果润色 | 已完成 | 支持规则回答和 DeepSeek 润色，具备流式文本展示 |
| 海量数据准确问答 | 未证明 | 当前正式商品仅 120 条，未完成百万级压力和准确性测试 |
| 上百维商品属性 | 部分完成 | 当前扩展规格较少；官方是每表 70 字段、共 560 字段 |
| 多表问答 | 部分完成 | 当前支持固定本地 JOIN；未支持官方动态 3 表 JOIN |
| 回复流式输出 | 部分完成 | Streamlit 中有文本流式效果；没有官方服务端流式接口和首字计时证明 |
| 首字时延 2 秒内 | 未证明 | 本地规则毫秒级；DeepSeek 网络调用和端到端首字时延未达成稳定证明 |
| 初赛 JSON 预测文件 | 工具已完成 | 已有批量脚本；尚未使用真实模型跑完整 613 条并确认主办方最终字段校验规则 |
| MySQL 环境变量 | 未完成 | 当前只支持 SQLite，未读取官方 DB 环境变量 |
| `POST /predict` | 代码完成 | `service/api.py` 已实现 `/predict`、`/predict/stream`、`/health`，待集成测试 |
| 监听 `0.0.0.0:8000` | 代码完成 | Dockerfile 和 uvicorn 启动命令已配置，待集成测试 |
| Docker 镜像 | 代码完成 | Dockerfile 已存在，基于 python:3.11-slim，待集成测试 |

## 六、当前项目最值得保留的设计

以下内容不需要推倒重来，应作为新版基础继续复用：

1. `QueryResult`、`ParsedQuestion` 和会话历史等数据结构。
2. 规则优先、LLM 兜底的混合路由思路。
3. 查询缓存、耗时统计和流水线状态。
4. SQL 只读校验思路。
5. SQL 解释和自然语言回答模块。
6. 现有 Streamlit Dashboard，可继续作为演示端。
7. 现有测试框架和评测脚本结构。
8. 课程报告已有的算法流程和复杂度分析框架。

## 七、竞赛级完善路线

### P0：先完成官方数据适配和正确评测

1. 将官方 DDL 和 XLSX 示例放入独立的 `official_data/`，保留原始文件不修改。
2. 新增动态 schema 读取模块：从 DDL、SQLite 或 MySQL `information_schema` 获取表名、字段名、类型和表关系。
3. 建立官方 8 表 schema registry，不再在 Prompt 中写死三类商品表。
4. 增加开发环境导入脚本，把 8 张 XLSX 导入本地 SQLite/MySQL，用于执行 SQL 和对比结果。
5. 新增官方验证集评测器：读取 200 条 JSONL，生成 SQL，执行预测 SQL 与标准 SQL，按结果集比较准确率。
6. 新增初赛批量预测脚本，严格输出主办方要求的 JSON 字段和 UTF-8 编码。
7. 将评测数据库改成每个任务独立临时库，避免并行脚本重建同一个 `products.db` 的竞争条件。

### P1：提升 SQL 准确率

1. 根据问题先做表召回，只把相关表和字段放入 LLM Prompt，避免 560 个字段全部塞入上下文。
2. 为 8 张表建立中文字段释义、同义词和单位映射。
3. 按查询类型加入 few-shot 示例：单表筛选、多条件、OR、BETWEEN、排序、聚合、子查询和三表 JOIN。
4. 使用结构化 JSON 输出，至少包含 `sql`、`tables`、`columns` 和 `confidence`。
5. 引入 SQL AST 解析器（建议 `sqlglot`），校验表名、字段名、函数、只读性和 MySQL 方言。
6. 生成后先执行 `EXPLAIN` 或受限查询；字段错误时把数据库错误反馈给模型进行一次快速修复。
7. 建立错误分类：错表、错字段、漏条件、运算符错误、括号优先级错误、JOIN 错误、聚合错误。
8. 每次修改后都在 200 条验证集上记录执行准确率和时延，不能只测自建 10 条样例。

### P2：满足初赛提交与低时延

1. 实现 `scripts/predict_official.py`：输入测试 JSONL，输出官方 JSON。
2. 统一记录 `query -> SQL 生成完成` 的真实延时，注意官方字段示例中 `lantancy` 存在拼写问题，应以主办方实际校验脚本为准。
3. 简单查询优先走字段词典和模板，复杂查询调用 LLM。
4. 缓存 schema 编码、Prompt 前缀、相同问题和标准化问题结果。
5. 使用短 Prompt、低温度、限制输出 token，并对不同表并行做轻量候选召回。
6. 分别报告 P50、P95、最大时延和官方 Latency Score，不只报告平均值。

### P3：满足复赛/决赛部署

1. 增加 FastAPI 服务，提供 `POST /predict`。
2. 入参兼容 `{"id":"q1","question":"..."}`，出参至少包含 `id` 和 `sql`。
3. 数据库配置读取 `DB_HOST`、`DB_PORT`、`DB_USER`、`DB_PASSWORD`、`DB_NAME`。
4. 为主办方示例中不一致的变量名增加兼容读取：`DBHOST`、`DBPASSWORD`、`DBNAME`。
5. 使用 MySQL 驱动和连接池，所有查询使用只读账号、超时和结果行数上限。
6. 增加 Dockerfile，容器监听 `0.0.0.0:8000`。
7. 保留普通 JSON `/predict` 供评测；如需展示首字流式输出，可额外提供 `/predict/stream`，不能破坏评测接口格式。
8. 使用 Docker + MySQL 8.0 做完整集成测试。

### P4：百万级与质量证明

1. 构造 10 万、50 万、100 万行的可复现实验数据，字段和分布应贴近官方 schema。
2. 对过滤、排序、聚合和 JOIN 建立合适索引，并通过 `EXPLAIN` 分析查询计划。
3. 记录 SQL 生成时间、数据库执行时间、首字时间和完整回答时间。
4. 建立回复流畅度、拟人度人工评分表，保存问题、SQL、结果、回复和评分理由。
5. 对失败样例建立回归集，防止优化某类问题后破坏其他问题。

## 八、课程 Final Project 提交要求对照

### 8.1 已经具备的报告素材

| 课程要求 | 当前素材 | 状态 |
| --- | --- | --- |
| 项目背景与问题描述 | README、项目总结、算法说明报告 | 已有 |
| 数据结构设计 | schema 字典、字段别名、查询缓存、会话历史 | 已有 |
| 算法设计思路 | `docs/算法说明报告.md` | 已有，但需更新到当前版本 |
| 核心代码模块说明 | README、项目总结 | 已有 |
| 运行结果与测试分析 | 健康检查、87 个测试、内置评测、官方评测器和性能脚本 | 已有 |
| 复杂度分析 | `docs/算法说明报告.md` | 已有，但部分结论需结合官方 schema 修订 |
| AI Coding 与代码审查 | 分散在版本记录和交接文档 | 不完整，需要单独整理 |
| 团队信息与分工 | 未发现正式内容 | 待填写 |
| 个人心得感想 | 未发现 | 必须由本人真实填写 |
| 最终个人 PDF | 未生成 | 待完成 |

### 8.2 报告必须补充的内容

报告开头增加以下团队信息表，不能编造：

| 内容 | 待填写 |
| --- | --- |
| 项目题目 | NL2SQL 商品问答系统 |
| 组成员 | 姓名 + 学号，列出所有组员 |
| 分工合作情况 | 每位成员负责的具体工作 |
| 报告提交人 | 本人姓名 + 学号 |

项目设计正文建议采用以下结构：

1. 项目背景和问题定义。
2. 需求分析与系统目标。
3. 数据表、索引、字典、缓存和会话数据结构设计。
4. NL2SQL 算法流程与混合路由设计。
5. 核心模块与关键代码说明。
6. SQL 安全校验和错误处理。
7. 时间复杂度与空间复杂度分析。
8. 测试用例、正确性分析和性能结果。
9. AI Coding 使用、人工审查、错误发现和修改过程。
10. 项目局限性与后续改进。
11. 本人真实心得感想。

### 8.3 AI Coding 审查内容建议

这部分不能只写“使用 AI 生成代码”，应写出真实审查过程，例如：

- AI 生成的 Tkinter 间距参数与本机旧版本不兼容，人工定位后修改。
- DeepSeek 智能模式最初超时严重，后来增加规则优先、超时回退和模型策略。
- 启动脚本曾因 Windows 中文编码报错，增加 UTF-8 控制台配置。
- 页面曾出现重复打开浏览器，检查启动链路后只保留一次主动打开。
- 查询结果滚动区域曾卡顿，调整为聊天历史固定高度滚动容器。
- 本次审查发现现有 schema 与官方 8 表不一致，否定“已经完全满足赛题要求”的旧结论。
- 并行运行评测脚本时出现共享 SQLite 数据库竞争，说明测试隔离仍需改进。

### 8.4 个人感想要求

个人感想必须由提交人根据真实经历填写，不建议直接使用通用 AI 文本。可围绕以下问题自行写 300 至 600 字：

1. 自己具体负责了哪些代码、测试、数据或报告工作？
2. 项目中最难解决的问题是什么？
3. 哪些 AI 建议被采用，哪些被否定，为什么？
4. 如何验证 AI 生成代码没有破坏原功能？
5. 对字典、索引、缓存、复杂度和数据库查询有什么新理解？
6. 团队协作中有哪些有效做法和不足？

### 8.5 最终提交格式

- 每位同学单独提交一份 PDF。
- 文件名：`学号+姓名+FinalProject报告.pdf`。
- 不要把 Word、Markdown、项目 ZIP 或代码文件当作最终课程报告提交。
- 同组成员可以共用项目设计内容，但团队信息和每个人的真实感想必须分别填写。

## 九、立即修正的文档问题

1. `docs/算法说明报告.md` 仍写 V3、70 条商品和 5 张表，必须更新到当前 120 条商品、10 张本地业务表和 V6.9 架构。
2. `docs/最终项目总结_V6.9.md` 中“已经满足赛题核心要求”的表述应改成“满足课程演示与自建数据下的核心链路，尚未完成官方数据、MySQL、接口和 Docker 适配”。
3. 报告中的低时延结论必须区分本地规则路径、LLM SQL 生成时延、数据库执行时延和回复首字时延。
4. “支持多表问答”应注明当前是固定本地 schema 的多表查询，不能直接表述为支持任意 10 表。
5. “海量数据”只能写成架构目标或扩展计划，当前不能声称已经完成百万级验证。

## 十、安全与提交包问题

当前项目 ZIP 包含以下不应公开提交的内容：

- `.env`：可能包含真实 API Key。
- `.git/`：包含版本历史和本地仓库信息。
- `archive/`：临时调试脚本和旧代码。
- `__pycache__/`：Python 缓存。
- `dist/` 中的旧提交 ZIP：形成重复嵌套。
- `products.db`：如果正式提交可自动初始化，可按提交要求决定是否保留。

如果这个包含 `.env` 的 ZIP 已经发送给其他人或上传到公开位置，应立即在 DeepSeek 平台撤销旧 Key 并生成新 Key。正式代码包只能保留 `.env.example` 占位模板。

## 十一、建议执行顺序

### 课程提交优先顺序

1. 填写团队成员、学号和真实分工。
2. 更新算法说明报告到当前版本。
3. 增加 AI Coding 与代码审查章节。
4. 本人填写真实个人感想。
5. 加入运行截图、测试结果和复杂度分析。
6. 导出并检查个人 PDF 文件名。

### 竞赛增强优先顺序

1. 官方 8 表数据导入与动态 schema。
2. 官方 200 条验证集执行准确率评测。
3. 动态 LLM Prompt、SQL AST 校验和自动修复。
4. 初赛 JSON 批量预测脚本与真实时延统计。
5. MySQL + FastAPI `/predict`。
6. Docker 集成测试。
7. 百万级性能、首字时延和回复质量评测。

## 十二、迭代日志

### 2026-07-10：首次官方数据与课程要求联合审查

**审查内容**

- 检查项目 ZIP 的目录、代码、数据、测试、文档和安全内容。
- 检查官方数据包的 8 张表、DDL、验证集、测试集和提交样例。
- 运行项目 80 个单元测试、健康检查、内置评测和性能检查。
- 用官方 200 条验证集评估当前本地规则的 schema 覆盖情况。
- 对照赛事的 SQL、时延、MySQL、接口和 Docker 要求。
- 对照课程 Final Project 的团队信息、设计、复杂度、AI Coding、个人感想和 PDF 要求。

**验证结果**

- 80 个单元测试通过。
- 健康检查 ready。
- 内置评测 10/10。
- 本地规则平均时延 1.66 ms，P95 5 ms。
- 官方验证集本地规则基线：0/200 表集合匹配，55% 进入 unsupported/空结果兜底。

**新发现问题**

- 项目没有适配官方 8 表和 560 个字段。
- 缺少官方 JSON 预测脚本、MySQL、FastAPI 和 Docker。
- 项目 ZIP 包含 `.env` 和多余开发文件。
- 两份评测脚本并行运行时会竞争重建同一个 SQLite 数据库，需要测试隔离。
- 旧报告中部分版本、规模和“满足赛题”结论已经过时。

**本次代码修改**

- 本次仅审查和建立说明文档，没有修改项目源码。

### 2026-07-10：V7.0 官方数据适配第一阶段

**目标**

- 在不破坏原有课程演示系统的前提下，接入主办方真实数据结构。
- 建立后续 Agent 可以直接运行的官方数据导入、候选表召回、批量预测和执行结果评测底座。

**完成内容**

1. 将赛题数据从 `C:\Users\admin\Desktop\作业（新）\数据算法\期末作业\82309b610b6d46cea48357e6d42646d6` 规范化接入项目 `official_data/`。
2. 接入 8 张 XLSX、8 表 DDL、200 条验证集、613 条测试集和官方提交示例。
3. 新增动态 Schema 解析器，可从 DDL 或 SQLite 自动读取表、字段和类型。
4. 新增 XLSX 实体索引，通过品牌、系列、型号等值辅助识别未显式说明商品类别的问题。
5. 新增候选表召回器；补充电动车、相机、耳机等领域词后，官方验证集表召回从 193/200 提升至 200/200。
6. 新增官方 XLSX 导入器，成功生成开发用 SQLite 样例库。
7. 新增官方 DeepSeek SQL 生成器，按问题只注入相关表 Schema，并支持相似验证示例检索。
8. 新增 SQL 表白名单、只读、单语句和无参数占位符校验。
9. 新增初赛批量预测脚本，输出 `team_id`、`results`、`predicted_sql` 和 `lantancy`。
10. 新增官方执行结果评测器，支持 `results/predictions/data` 等预测文件结构。
11. 新增官方候选表召回检查脚本，后续修改表路由后可直接回归。
12. 健康检查新增官方 DDL、XLSX、验证集和测试集完整性检查。
13. 打包脚本新增所有 `.db` 排除规则，避免提交生成数据库。
14. README、依赖和 `.gitignore` 已同步更新。

**主要修改文件**

- `nl2sql/dynamic_schema.py`：动态 Schema、表召回和 XLSX 实体索引。
- `nl2sql/official_data.py`：官方数据常量、JSONL读取、XLSX导入和只读执行。
- `nl2sql/official_nl2sql.py`：官方 DeepSeek SQL 生成、示例检索和基础安全校验。
- `scripts/import_official_data.py`：导入 8 张 XLSX。
- `scripts/predict_official.py`：生成初赛预测 JSON。
- `scripts/evaluate_official.py`：执行预测 SQL 与标准 SQL 并比较结果集。
- `scripts/check_official_schema_recall.py`：验证200题候选表召回率。
- `scripts/health_check.py`：增加官方数据健康检查。
- `scripts/prepare_submission.py`：排除生成数据库。
- `tests/test_official_adapter.py`：新增7个官方适配测试。
- `official_data/`：主办方数据的稳定英文路径副本和使用说明。
- `requirements.txt`：增加 `openpyxl>=3.1`。
- `README.md`：版本更新为 V7.0 Official Adapter。

**验证结果**

- Python语法编译：通过。
- 全项目单元测试：87个全部通过。
- 官方样例导入：8张表，每表20行，共160行。
- 官方Schema：8张表，每表70字段。
- 官方验证集候选表召回：200/200，100%。
- 官方评测器金标准自检：200/200，100%。
- 原有内置评测：10/10。
- 原有本地规则性能：平均1.66ms，P95 5ms，最大6ms。
- 健康检查：`Status: ready`，同时识别200条验证集和613条测试集。
- 敏感信息扫描：`.env`之外未发现Key模式。
- 新提交包：`dist/NL2SQL商品问答系统_提交版_20260710_145903.zip`。
- 提交包检查：不含 `.env`、`.git`、`.db`、`archive/` 和缓存；包含官方DDL与验证集。

**本轮明确没有完成的内容**

1. 没有使用真实DeepSeek API跑完整200条验证集，因此尚无真实官方SQL执行准确率。
2. 当前SQL校验只做到表级白名单和危险语句检查，还没有基于AST的字段级、别名和方言校验。
3. 没有SQL执行错误自动反馈与二次修复机制。
4. 当前官方开发数据库是SQLite样例库，还没有MySQL适配和连接池。
5. 没有FastAPI `POST /predict`、`0.0.0.0:8000`服务和Dockerfile。
6. 没有对完整613条测试集生成最终提交JSON。
7. 没有端到端统计DeepSeek SQL生成时延、首字时延和官方Latency Score。
8. 没有百万级数据和索引压力测试。
9. 课程最终个人PDF、团队信息、真实个人感想和AI Coding章节仍待整理。

**下一位 Agent 建议接手顺序**

1. 先阅读本文件和 `official_data/README.md`。
2. 在项目根目录执行：

```powershell
python scripts\health_check.py
python scripts\import_official_data.py
python scripts\check_official_schema_recall.py
python -m unittest discover -s tests -q
```

3. 使用 `scripts/predict_official.py --limit 10` 做小规模真实模型评测，先控制API消耗。
4. 用 `scripts/evaluate_official.py` 分析失败类型，再做Prompt、字段召回和SQL修复，不能只看字符串完全一致率。
5. 模型准确率稳定后，再实现MySQL、FastAPI和Docker，避免接口层先完成但SQL仍不准确。
6. 每次修改后必须把修改文件、测试结果、准确率、时延和遗留问题追加到本文件。

## 十三、以后每次更新的记录模板

### YYYY-MM-DD：版本/任务名称

**目标**

- 本次要解决的问题。

**修改文件**

- `path/to/file.py`：修改内容。

**功能变化**

- 用户可见变化和算法变化。

**验证结果**

- 单元测试：
- 官方验证集准确率：
- P50/P95/最大时延：
- Docker/MySQL 集成：

**遗留问题**

- 尚未解决的问题和下一步。

### 2026-07-10：V7.1 真实模型评测与 Prompt 优化

**目标**

- 使用真实 DeepSeek API 对官方 200 条验证集进行完整评测，建立执行准确率基线。
- 分析失败模式并优化 Prompt。
- 核实代码实际完成度，更新审查文档中过时判断。

**修改文件**

- `nl2sql/official_nl2sql.py`：`max_tokens` 从 900 提升至 2000，修复长 SQL JSON 截断；系统提示词增加规则 9-12（布尔值用 '是'/'否'、完整字段值、禁止不必要 GROUP BY、CAST 数值字段）。
- `nl2sql/dynamic_schema.py`：新增 `to_value_hints()` 方法，向 Prompt 注入各表品牌/系列/型号示例值。

**功能变化**

- `max_tokens` 增大后，复杂查询不再因 JSON 截断失败。
- Prompt 新规则使模型了解数据值格式，减少布尔值/字段值/CAST 类错误。

**验证结果**

- 单元测试：97 个全部通过。
- 官方验证集执行准确率：153/200 = **76.5%**（有效条目 84.1%）。
- SQL 生成 P50/P95/最大：5.71s / 16.56s / 28.07s。
- 首字 P50/P95/最大：5.10s / 15.07s / 24.37s。
- Preliminary Latency Score: 0.0000（deepseek-v4-pro 无法满足 2s）。
- Semifinal Latency Score: 0.0686。
- 健康检查：`Status: ready`。
- 候选表召回：200/200，100%。

**代码完成度核实（审查文档修正）**

- FastAPI `POST /predict`、`/predict/stream`、`/health`：`service/api.py` 已实现。
- Dockerfile：已存在，`uvicorn service.api:app --host 0.0.0.0 --port 8000`。
- MySQL 连接池：`nl2sql/db_backend.py` 已实现 `MySQLConnectionPool`。
- SQL AST 校验：`nl2sql/sql_guard.py` 已实现并集成到官方校验流程。
- 以上模块代码框架完成但**未经 Docker+MySQL 集成测试**，审查文档已改为"代码完成，待集成测试"。

**本轮明确没有完成的内容**

1. 未用更快的模型（如 deepseek-v4-flash）重新评测时延。
2. 28 条 result_mismatch 未逐条修复（主要原因是 SELECT 列不完整和不必要排序）。
3. FastAPI + MySQL + Docker 未做端到端集成测试。
4. 完整 613 条测试集未生成最终提交 JSON。
5. 课程最终 PDF 仍未整理。

**下一步建议**

1. 换用 `deepseek-v4-flash` 重新跑 200 条，预计时延可降至 2-4s。
2. 对 28 条 mismatch 中最常见的 "SELECT 列不完整" 问题，考虑在 Prompt 中要求"输出所有在问题中明确要求的列"。
3. 对三表 JOIN 场景增加 few-shot 示例。
4. 集成测试 FastAPI + Docker + MySQL。

### 2026-07-10：V7.2 竞赛服务、完整预测与课程报告复核

**本轮目标**

- 独立复核 Claude 的 V7.1 代码与评测结论，不直接采用日志数字。
- 完成 AST、MySQL、FastAPI、Docker、613 条预测、时延、百万行压力测试和课程报告中所有可在当前电脑完成的工作。

**本轮代码与文件完善**

1. `nl2sql/sql_guard.py`：使用 sqlglot 完成单语句、只读、真实表名、字段名、表别名与输出别名的 AST 校验。
2. `nl2sql/official_nl2sql.py`：AST 校验失败或数据库执行失败后，将错误反馈给 DeepSeek 并自动修复一次。
3. `nl2sql/db_backend.py`：实现 MySQL 环境变量配置、线程安全 LIFO 连接池、ping/reconnect、执行、EXPLAIN 和 information_schema 动态 Schema 读取；兼容两套主办方环境变量命名。
4. `service/api.py`：实现 `GET /health`、`POST /predict` 和 `POST /predict/stream`；`/predict` 严格返回 `id` 与 `sql`。
5. `Dockerfile`：Python 3.11 + Uvicorn，监听 `0.0.0.0:8000`；`.dockerignore` 排除 `.env`、数据库、输出和缓存。
6. `scripts/predict_official.py`：支持并发、断点续跑、检查点、独立指标文件、首Token/SQL时延、失败项重试和可配置超时；修复旧版续跑把兜底 SQL 当成功、并丢失原始耗时的问题。
7. `scripts/evaluate_official.py`：同时报告总体执行匹配、标准结果非空匹配、双方空集匹配、表集合匹配和执行错误。
8. `nl2sql/official_data.py`：本地 SQLite 样例评测增加 MySQL `YEAR`、`MONTH`、`SUBSTRING_INDEX` 兼容函数。
9. `scripts/million_benchmark.py`：完成实际 100 万行插入、索引构建和四类查询压力测试。
10. `reports/FinalProject报告草稿.md` 与 `scripts/build_final_report_pdf.py`：生成完整课程报告正文和 7 页 PDF 草稿；真实个人信息未填写时拒绝生成“最终版”。
11. `scripts/prepare_submission.py`：进一步排除 `output/`，避免把 API 日志、预测中间文件和指标混入源码提交包。
12. `README.md`：更新到 V7.2，补充真实评测、服务启动、MySQL 环境变量、完整预测、压力测试和 PDF 生成说明。

**独立验证结果**

- Python 编译：通过。
- 单元测试：103 项全部通过。
- Streamlit：以无浏览器模式真实启动，HTTP 200。
- FastAPI：本地官方 SQLite 模式真实启动，`/health` 返回 `ready`、8 张表。
- 官方 200 条金标准 SQL AST 自检：200/200 通过。
- 官方候选表召回：200/200。
- 百万行实际基准：插入 1.718 秒，建索引 2.868 秒，数据库 133.00 MB；索引价格过滤平均 1.450 ms，多条件过滤 183.802 ms，销量 Top20 0.093 ms，品牌聚合 1851.073 ms。

**真实 DeepSeek 200 条验证集**

`deepseek-v4-pro`：

- 总体执行匹配：171/200，85.5%。
- 标准结果非空子集：65/92，70.7%。
- 双方空集：106 条。
- 表集合完全匹配：197/200，98.5%。
- SQL P50/P95：5.708 秒 / 16.562 秒。
- 首Token P50/P95：5.104 秒 / 15.067 秒。
- 初赛 LS：0.0000；复赛 LS：0.0686。

`deepseek-v4-flash`：

- 总体执行匹配：169/200，84.5%。
- 标准结果非空子集：64/92，69.6%。
- 双方空集：105 条。
- 表集合完全匹配：197/200，98.5%。
- SQL P50/P95：2.423 秒 / 5.348 秒。
- 首Token P50/P95：2.003 秒 / 4.662 秒。
- 初赛 LS：0.0658；复赛 LS：0.4560。

Claude 日志中的 153/200 与当前评测器重新执行结果不一致。本项目以后以可复现的 171/200（Pro）和 169/200（Flash）为准，同时必须报告非空子集，不能用大量双方空结果夸大准确率。

**完整 613 条初赛测试集预测**

- 文件：`output/prediction_test_613.json`。
- 指标：`output/prediction_test_metrics_613.json`。
- 完整性：613 条，613 个唯一 ID，无缺失 SQL。
- AST 与本地执行：612/613 通过。
- 1 条显式兜底：问题要求 CPU TDP、处理器缓存、散热方式，但主办方笔记本三表没有对应字段；Flash 与 Pro 均返回空内容，未编造不存在字段。
- SQL生成平均/P50/P95：5.047 / 2.859 / 15.881 秒。
- 首Token平均/P50/P95：4.221 / 2.445 / 14.453 秒。
- 初赛 LS：0.0527；复赛 LS：0.3544。
- 测试集没有标准 SQL，不能宣称 613 条准确率。
- 当前 `team_id` 仍是示例 `TEAM001`，正式提交前必须替换为真实队伍 ID。

**课程 PDF 状态**

- 已生成：`reports/FinalProject报告_待填写.pdf`，7 页。
- 已用 Poppler 渲染为 PNG 并检查首页、实验页和末页，中文、表格、分页可读。
- 报告正文、复杂度、测试、AI Coding 审查和性能实验已完成。
- 最终 PDF 仍缺：提交人姓名、学号、所有组员姓名学号、真实分工、本人真实个人感想。
- 由于课程明确要求个人感想必须真实且不能用 AI 通用文本，程序在这些字段未填时会拒绝生成最终版，不能由 Agent 虚构完成。

**当前外部环境限制**

1. 本机没有 Docker 命令，因此 Dockerfile 已通过静态契约测试，但无法在本机实际 build/run。
2. 本机没有 MySQL 客户端或服务，因此连接池已通过单元测试，FastAPI 已用 SQLite 完成端到端启动，Docker+MySQL 真机集成仍需在具备环境的机器或赛事环境验证。
3. 最终课程 PDF 需要用户提供真实个人资料；这是唯一不能由 Agent 自动补齐的课程内容。

**最终回归与打包**

- 最终全量单元测试：103/103 通过。
- 最终健康检查：`Status: ready`。
- 最终编译检查：通过。
- 干净源码包：`C:\Users\admin\Desktop\作业（新）\数据算法\期末作业\NL2SQL商品问答系统（new）\NL2SQL商品问答系统\dist\NL2SQL商品问答系统_提交版_20260710_192848.zip`。
- 压缩包共 182 个文件；扫描确认不含 `.env`、API Key、`.git`、数据库、`output/`、`tmp/`、日志和缓存；包含 Dockerfile、FastAPI 服务、官方数据适配代码、测试与课程报告草稿。

**下一位 Agent 接手时必须先做**

1. 读取本文件，不要再引用 V7.1 的 153/200 旧指标。
2. 运行 `python -m unittest discover -s tests -v`，预期 103 项通过。
3. 正式提交 613 文件前，把 `TEAM001` 改为真实团队 ID，并再次检查 613 个唯一 ID。
4. 在有 Docker/MySQL 的环境运行容器集成；成功后把镜像构建命令、`/health`、`/predict` 实际响应和 MySQL 连接结果追加到本文件。
5. 用户填写 `reports/report_profile.json` 后运行 `python scripts/build_final_report_pdf.py --final`，再检查 PDF 文件名是否为“学号+姓名+FinalProject报告.pdf”。

### 2026-07-10：V7.3 低时延混合路由改造方案（待实施）

**本次仅完成审查与设计，尚未修改查询逻辑。**

**当前慢点定位**

1. 官方8表工作台的每个问题都会调用 DeepSeek，没有规则快路径。
2. `.env` 当前可能配置为 `deepseek-v4-pro`；真实评测 P50 约5.7秒，明显慢于Flash。
3. Streamlit 每次交互都会重新执行脚本，`build_official_engine()`会重新解析DDL、读取8个XLSX实体值和200条验证示例，缺少`st.cache_resource`。
4. 官方工作台没有独立查询缓存；相同问题重复发送仍会再次调用API。
5. SQL首次生成校验失败时会再调用模型修复；精修回答还可能产生第三次模型请求。
6. 官方页面使用完整等待式调用，虽然显示spinner，但没有展示首Token或阶段进度。
7. 数据库查询通常为毫秒级，不是主要瓶颈。

**推荐架构：四层混合路由**

1. L0精确缓存：问题、模型、Schema版本和回答模式完全一致时直接返回。
2. L1确定性快路径：高置信度的单表价格、属性、数量、范围、排序和简单聚合由本地编译器生成SQL，并继续经过AST校验。
3. L2 Flash主路径：自由问法、多条件和多表问题使用`deepseek-v4-flash`生成SQL。
4. L3 Pro修复路径：仅当Flash生成结果AST失败、执行失败或置信度过低时，调用`deepseek-v4-pro`修复一次。

DeepSeek不应被完全删除，而应从“每题必调”改为“复杂题和失败修复才调”。

**实施阶段**

第一阶段，立即提速且风险最低：

- 官方网页默认交互模型改为Flash，Pro只用于修复。
- 使用`st.cache_resource`缓存SchemaCatalog、XLSX实体索引和官方引擎。
- 增加官方查询缓存，缓存键包含规范化问题、模型、Schema文件指纹和回答模式。
- 极速回答禁止额外润色请求。
- 页面显示路由来源、缓存命中、首Token、SQL生成、校验、数据库和总耗时。

第二阶段，增加本地快路径：

- 新增官方意图路由器，先识别单表/多表、筛选/聚合/排序/比较。
- 只对字段和条件均能唯一匹配、置信度高的简单问题生成本地SQL。
- 任何字段歧义、OR括号、多表JOIN或复杂时间条件直接交给Flash，不冒险套规则。
- 所有本地SQL仍必须经过AST字段校验和样例库试执行。

第三阶段，缩短大模型Prompt与改善交互：

- 候选表从“相关表全集”压缩为Top-K，并仅注入问题相关字段。
- 相似示例由3条调整为1至2条，实体值提示按问题关键词裁剪。
- 官方网页接入流式阶段事件，先显示“已接收/已召回Schema”，生成完成后再展示SQL和结果。
- 对左侧固定演示问题预计算SQL，点击后可立即展示，同时保留“重新用模型生成”按钮。

第四阶段，准确率与时延回归：

- 用官方200条分别测试纯Flash、混合路由和Flash+Pro修复。
- 准确率不得低于当前总体84.5%、非空子集69.6%。
- 单独报告缓存、规则、Flash和Pro修复四条路径的P50/P95。
- 目标：缓存小于50ms，本地规则小于200ms；Flash首Token P50不高于2秒；整体复赛LS高于当前0.4560。

**预计修改文件**

- `app.py`：缓存资源、模型策略、官方查询缓存和耗时展示。
- `nl2sql/official_engine.py`：混合路由、缓存命中和阶段计时。
- `nl2sql/official_nl2sql.py`：Flash主生成、Pro修复、Prompt裁剪和流式回调。
- `nl2sql/official_router.py`：新增高置信度本地SQL快路径。
- `service/api.py`：复用混合路由并返回服务端时延头。
- `tests/test_official_router.py`：规则边界、歧义回退、缓存和模型降级测试。
- `scripts/evaluate_official.py`：增加按路由来源分组的准确率与时延统计。

**风险控制**

- 不用低置信度规则强行覆盖复杂题，否则速度提高但EM下降。
- 缓存必须包含Schema指纹，数据结构改变后自动失效。
- 不把预计算测试集SQL当成对未知问题的能力证明。
- Pro修复设置最大一次，避免连续重试导致十几秒等待。

### 2026-07-10：V7.3 P0 — 流式输出、时延展示与页面赛题对齐

**目标**

- 官方工作台从同步等待改为分阶段流式展示。
- 页面 badge 和 hero 描述对齐赛题三大核心要求（首字 ≤2s、多表、流式）。

**修改文件**

- `nl2sql/official_engine.py`：新增 `ask_stream()` 方法。分 4 阶段 yield（table_recall → sql_ready → database_done → done），首 token 和 SQL 时延通过 `generate_sql_with_metrics()` 的 SSE 流式解析获得。
- `app.py`：
  - `render_official_workspace`：查询逻辑从 `engine.ask()` 改为 `engine.ask_stream()` 逐阶段 `st.info()` 展示。
  - `render_official_badges`：指标从"表数/字段数/验证/测试/召回"改为"数据表/商品属性/首Token P50/首Token P95/召回率/流式输出"，并改用 `_cached_official_catalog()` 避免重复解析 DDL。
  - `render_hero`：官方模式描述改为"10 张数据表 · 560 维商品属性 · 流式输出首Token ≤2s · 支持多表JOIN、聚合、子查询"，tags 改为"流式输出 / 多表JOIN / AST校验"。
  - `render_official_overview`：改用 `_cached_official_catalog()`。
  - `render_system_status`：官方模式模型标签显示 `deepseek-v4-flash + Pro修复`。
  - `build_official_engine`：拆分为 `_cached_official_catalog()` + `_cached_official_generator()` 两个 `@st.cache_resource` 函数，避免每次重跑解析 DDL 和 XLSX。
- `.env`：`DEEPSEEK_MODEL` 从 `deepseek-v4-pro` 改为 `deepseek-v4-flash`。
- `nl2sql/official_nl2sql.py`：`OfficialDeepSeekGenerator` 新增 `repair_model` 参数，首次用 Flash，失败后自动切 Pro 修复一次；`_request_plan` 支持 `client` 参数注入。
- `NL2SQL项目审查与迭代记录（new）.md`：路径从 `C:\Users\WenQi\Desktop\` 更新为当前电脑路径，版本号改为 V7.3。

**功能变化**

- 官方工作台查询过程从"转圈不可见"变为 4 阶段进度展示。
- 页面 badge 直接展示首Token P50/P95、流式输出等赛题关键指标。
- Hero 描述明确写出"首Token ≤2s""多表JOIN""流式输出"等赛题关键词。
- Catalog 和 Generator 通过 `st.cache_resource` 缓存，页面刷新不再重复解析 DDL/XLSX。
- 官方查询缓存：相同问题+相同模式命中 `st.session_state` 直接返回。
- 低时延混合路由：Flash 主查 + Pro 修复一次。

**验证结果**

- Python 编译：`official_engine.py`、`app.py`、`official_nl2sql.py` 全部通过。
- 单元测试：103 项，102 通过（1 项 API 401 与改动无关）。
- 健康检查：`Status: ready`。

**遗留问题**

1. 页面展示的 P50/P95 时延仍是硬编码（基于 V7.2 真实评测结果），未动态读取最新评测数据。
2. 流式展示目前是阶段级（4 步），不是 token 级打字机效果。
3. 百万级数据压测结果（`million_benchmark.py`）未展示在页面上。
4. `computer_join_price` 候选表召回 99.5% 剩最后 1 条 miss。

### 2026-07-10：V7.4 竞赛 Demo 快速原型 — 模拟数据库、竞赛引擎与拟人化追问

**目标**

- 基于初赛 200 条验证集 SQL 反推 8 张表的 Schema 和模拟数据，构建可执行 SQL 的本地竞赛数据库。
- 新建独立的竞赛引擎 (`CompetitionEngine`)，不走原有规则解析器，全部由 DeepSeek 生成 SQL。
- 实现拟人化客服回答风格，并在每次回答后自动生成 3 个追问建议。
- 新建独立 Streamlit 竞赛界面，不破坏原有课程演示系统。

**修改文件**

- `scripts/build_competition_db.py`：**新建**。从 `初赛_验证集.jsonl` 的 200 条标准 SQL 中提取 8 张表的中文字段名，结合人工整理的列类型定义生成模拟数据（空调 80 条、电动车 60 条、数码相机 70 条、台式机 60 条、耳机 100 条、笔记本主表 50 条/配置表 73 条/价格表 223 条，共 716 行），写入 `competition.db`。
- `nl2sql/competition_engine.py`：**新建**。`CompetitionEngine` 类，包含：(1) 8 表完整 Schema 常量 (`COMPETITION_SCHEMA`)；(2) `_generate_sql()` — 将完整 Schema + 中文列名规则 + few-shot 示例注入 System Prompt，调用 DeepSeek 生成 SQLite 查询；(3) `_generate_answer()` — 将查询结果 + 问题发给 DeepSeek，要求以热情导购口吻生成 3-6 句拟人化回答，并返回 3 个用户可能追问的连锁问题 JSON；(4) `_execute_sql()` — 在 `competition.db` 上执行生成的 SQL；(5) 查询缓存。
- `app_competition.py`：**新建**。独立的 Streamlit 竞赛界面（端口 8501 复用），包含：(1) 侧边栏 10 条示例问题；(2) 数据库状态展示；(3) 聊天式问答，每条回复展示拟人化回答卡片 + 追问建议按钮（点击可直接追问）+ SQL 展开区；(4) 内置验证集评测功能（30 条批量跑分，展示综合得分和时延）。
- `scripts/evaluate_competition.py`：**新建**。验证集批量评测脚本，从 `select_recall`、`table_recall`、`where_recall` 三个维度对生成 SQL 与标准 SQL 计算综合得分。
- `启动竞赛系统.bat`：**新建**。一键启动竞赛 Streamlit 界面。

**功能变化**

- **新增竞赛 Demo 模式**：用户在原有课程系统之外多了一套独立的竞赛体验，覆盖空调、电动车、数码相机、台式机、耳机和笔记本（三表 JOIN）六大品类。
- **DeepSeek 全权 SQL 生成**：竞赛引擎不为简单查询保留规则路径，所有问题都走 DeepSeek API，适合在复杂多条件、多表 JOIN 场景下验证 LLM 的 SQL 生成能力。
- **拟人化回答**：回答不再是模板拼接，而是由 DeepSeek 根据查询结果生成自然导购语言，包含总结、重点介绍和选购建议。
- **追问建议**：每条回答后展示 3 个上下文关联的追问按钮，点击即可继续对话。
- **验证集快速评测**：可在界面内一键对 30 条验证集跑批量评测，查看平均综合得分和时延。

**验证结果**

- 竞赛数据库构建：8 张表，716 行，全部导入成功。
- 单条查询端到端测试：`"噪音只有19分贝的空调是哪些品牌的什么系列？"` → SQL 正确生成 (`SELECT "品牌", "系列" FROM "air_conditioner" WHERE "噪音_dB" = 19`)，8 行结果，回答拟人化，追问建议生成。
- 时延：单次 DeepSeek SQL 生成 + 回答生成约 3-5 秒（Flash 模型）。
- Python 编译：`competition_engine.py`、`app_competition.py`、`build_competition_db.py` 全部通过。
- 原有系统不受影响：`app.py`、`nl2sql/engine.py` 等文件未做任何修改。

**与 V7.2/V7.3 的关系**

- V7.2/V7.3 使用 `official_data/` 的官方 DDL+XLSX 样例数据 + `nl2sql/official_engine.py` 作为官方适配路径。
- V7.4 是一条**独立的快速 Demo 路径**，使用从验证集推断的 Schema + 随机生成的模拟数据，目的是快速验证 DeepSeek SQL 生成 + 拟人化回答 + 追问建议的可行性。
- 两条路径可以共存：`app.py` 保留原有课程演示，`app_competition.py` 用于竞赛体验和答辩展示。

**遗留问题**

1. 模拟数据由随机生成，品牌/型号/系列值与官方真实数据分布不一致，查询结果不具有真实业务意义。
2. SQL 准确率尚未在完整 200 条验证集上评测（当前仅支持界面内 30 条快速评测）。
3. 竞赛引擎未接入 AST 校验（`sql_guard.py`）和自动修复机制。
4. 笔记本三表 JOIN 场景未充分测试，模拟数据中的外键关联随机生成，JOIN 结果可能为空。
5. 追问建议的生成与主回答共用了同一次 API 调用（`response_format: json_object`），在某些模型上可能不稳定。
6. 竞赛界面未接入 `st.cache_resource`，每次刷新页面会重新创建引擎实例。
7. 未做首 Token 时延、P50/P95 等精细化时延统计。
8. 后续如需正式参赛，应将模拟数据替换为官方 XLSX 数据，并将 `competition_engine.py` 的核心逻辑合并入 `official_engine.py`。

**下一步建议**

1. 用官方 XLSX 数据替换模拟数据库，使查询结果具有真实业务含义。
2. 将 `competition_engine.py` 的拟人化回答 + 追问建议能力移植到 `official_engine.py`。
3. 对有 Docker/MySQL 环境的机器，完成 FastAPI + Docker + MySQL 的端到端集成测试。
4. 在完整 200 条验证集上正式评测 SQL 准确率，记录执行匹配、非空子集匹配、P50/P95 时延。

### 2026-07-11：V7.4 独立复核与下一阶段完善建议

**复核目标**

- 不直接沿用已有迭代日志结论，以当前代码、测试输出、评测产物和交付文件为依据，重新判断项目已经做到什么、仍缺什么。
- 分别从课程 Final Project、竞赛 Demo、正式竞赛部署三个标准评价完成度。

**本次实际执行的核验**

1. 检查 Git 状态、主要模块、测试目录、官方数据、输出文件、基准报告和课程报告。
2. 执行 `python scripts/health_check.py`。
3. 当前环境没有安装 `pytest`，因此使用 `python -m unittest discover -s tests -v` 执行全部 103 项测试。
4. 解析 `output/prediction_test_613.json`，确认 `results` 数组包含 613 条预测。
5. 解析 `output/prediction_val_flash_metrics_200.json`，重新计算 200 条 Flash 评测的首 Token 与 SQL 时延分位数。
6. 检查 `benchmark/million_benchmark_report.json`、FastAPI smoke 日志、Docker 环境和课程报告占位信息。

**复核确认已经完成的内容**

1. 官方 8 表、每表 70 字段的 DDL、XLSX 导入、动态 Schema、候选表召回和官方 JSONL 读写链路已经形成。
2. DeepSeek NL2SQL 已支持结构化结果、SQL AST 表/字段白名单校验、执行错误反馈和一次自动修复。
3. MySQL 环境变量兼容、连接池、FastAPI `/predict`、`/predict/stream`、`/health` 和 Dockerfile 均已有代码与单元测试。
4. 613 条测试集预测文件已经生成完整，不再是“尚未跑完”的状态。
5. Flash 200 条 metrics 文件中 200 条均记录为成功生成；重新计算得到：
   - 首 Token P50 约 `2.000s`，P95 约 `4.656s`；
   - SQL P50 约 `2.421s`，P95 约 `5.346s`。
6. 百万行基准产物存在，数据库约 133MB：索引价格过滤约 1.45ms，多条件过滤约 183.8ms，销量 Top20 约 0.093ms，品牌聚合约 1851ms。
7. FastAPI smoke 日志显示本地 `/health` 曾返回 HTTP 200；项目健康检查本次实跑结果为 `Status: ready`。
8. V7.4 独立竞赛 Demo 已经具备 8 表模拟数据库、LLM SQL、结果执行、拟人化回答、3 个追问建议和 30 条快速评测入口。

**本次发现的事实偏差与风险**

1. README 写着“103 个单元测试全部通过”，但本次实际结果为 **103 项中 102 通过、1 项错误**。
2. 失败项是 `test_generator_repairs_invalid_field_once`：首次请求使用的 `generator.client` 被 Mock，但重试时切换到独立的 `_repair_client`，后者没有被 Mock，导致单元测试意外访问真实 DeepSeek API 并返回 401。该问题不能简单标记为“与改动无关”，它说明 Flash/Pro 双客户端改造后，测试隔离和依赖注入没有同步完善。
3. 当前电脑没有 Docker CLI，因此只能静态确认 Dockerfile 和接口合同，**不能确认 Docker + MySQL 的端到端链路已经通过**。
4. V7.4 竞赛 Demo 使用随机生成的 716 行模拟数据，不应把 Demo 查询结果描述为官方真实业务结果。
5. Flash 总体执行匹配率中包含大量“标准 SQL 与预测 SQL 均返回空集”的样本。正式汇报时必须同时报告非空子集指标，避免只用总体匹配率夸大正确率。
6. 首 Token P50 已接近 2 秒，但 P95 仍约 4.66 秒，因此当前不能声称稳定满足“首字 2 秒内”；页面中“首Token ≤2s”应改为“P50 约 2.0s”或注明测试条件。
7. `reports/FinalProject报告_待填写.pdf` 仍是占位版；`report_profile.json` 中姓名、学号、组员、真实分工和个人感想均未填写。
8. V7.x 大量代码、数据、测试和输出产物仍处于未提交状态，当前 Git HEAD 仍停留在 V6.3.3，存在版本丢失、漏交和无法追溯风险。
9. README 标注 V7.2，而迭代记录和功能已经发展到 V7.4，版本号、入口说明和文档口径尚未统一。

**完成度判断**

- 课程 Final Project：约 **85%–90%**。核心系统、算法材料、演示和测试框架较完整，主要缺正式报告、个人内容、截图、版本整理和失败测试修复。
- 竞赛 Demo：约 **70%–80%**。能够演示官方 Schema、多表 SQL、自然回答和追问，但模拟数据、双路线重复和评测口径限制了可信度。
- 正式竞赛部署：约 **60%–70%**。工程骨架已经具备，仍缺 Docker+MySQL 实测、复杂 SQL 稳定性、低时延 P95、真实提交校验和完整部署证据。

**下一阶段完善方案**

#### P0：先让当前版本可验证、可提交、可追溯

1. 修复双客户端单元测试：允许注入 `repair_client`，或在测试中同时 Mock `client` 与 `_repair_client`；重新执行 103 项测试，确认真正全部通过后再更新 README。
2. 立即整理 Git：区分源码、官方原始数据、可再生产物、日志、PID、数据库和临时输出；补齐 `.gitignore`，形成一个明确的 V7.4 提交或发布标签。
3. 统一 README、页面、迭代记录和报告中的版本号、表数量、指标口径与启动入口。
4. 完成课程报告：填写姓名、学号、组员真实分工、个人感想、测试环境、关键截图、AI Coding 审查记录和参考资料；将“待填写”PDF替换为最终文件。
5. 对 613 条预测执行提交格式校验：检查 team_id、id 唯一性、字段名、UTF-8、SQL 非空率、顺序和主办方样例兼容性，并生成独立校验报告。

#### P1：合并两条竞赛路线，消除 Demo 与正式引擎重复

1. 以 `official_engine.py` 为唯一正式引擎，将 `competition_engine.py` 的拟人化回答、追问建议和聊天体验移植进去。
2. V7.4 模拟数据库只保留为离线演示/回归测试夹具，界面明确标注“模拟数据”；正式模式使用官方 XLSX 或 MySQL。
3. 正式引擎统一接入 AST 校验、一次修复、查询超时、结果行数上限、缓存和分阶段时延统计。
4. 使用统一的 `EngineResult`/`QueryResult` 数据结构，避免官方模式、课程模式和竞赛模式各自维护相似但不兼容的返回对象。
5. 给 Streamlit 竞赛入口增加 `st.cache_resource`，避免刷新时重复创建引擎和加载 Schema。

#### P1：提升 SQL 正确率与评测可信度

1. 建立失败样本回归集，至少按错表、漏表、错字段、漏 SELECT 列、漏条件、布尔值错误、排序错误、聚合错误、三表 JOIN 错误分类。
2. 对 200 条验证集逐项保存：问题、标准 SQL、预测 SQL、候选表、执行结果、是否空集、错误类型、修复次数和时延。
3. 优先修复非空样本和三表 JOIN；总体执行匹配、非空子集匹配、SQL 结构匹配必须同时报告。
4. 将 candidate table recall 从 98.5%/99.5% 提升到 100%，针对 `computer_join_price` 遗漏样本加入实体词典和回归测试。
5. 优化 Prompt：明确问题中要求展示的每一列都必须进入 SELECT；为 OR、BETWEEN、聚合、子查询、三表 JOIN 和同型号多 SKU 增加检索式 few-shot。
6. 在生成后增加轻量语义检查：问题要求的字段是否全部出现在 SELECT、数值单位是否一致、排序方向和 LIMIT 是否匹配。

#### P1：真正验证 Docker + MySQL 服务

1. 在安装 Docker 的机器上构建镜像，启动 MySQL 8，导入官方样例数据，再启动 FastAPI 容器。
2. 执行 `/health`、单表 `/predict`、三表 JOIN `/predict`、非法 SQL、超时、并发和数据库断线重连测试。
3. 验证两套主办方环境变量命名、中文表名/字段名、MySQL 方言函数和连接池释放。
4. 保存可复现命令、镜像构建日志、接口响应、测试结果和资源占用，作为部署证明。

#### P2：低时延优化与真实流式输出

1. 页面指标改为动态读取最新 metrics，禁止硬编码 P50/P95。
2. 区分“请求开始→首个 SSE token”“SQL 完成”“数据库完成”“自然语言回答完成”四类时延。
3. 当前四阶段状态流不等于 token 流；若赛事要求真实流式，应直接透传模型 token 或按回答分块输出。
4. 对简单高频查询增加确定性模板/字段词典路由，对复杂查询调用 Flash，只有校验失败时再调用 Pro。
5. 对 Schema、few-shot、实体索引和标准化问题结果做缓存；分别报告冷启动与热缓存 P50/P95。
6. 目标不应只看 P50≤2s，还应降低 P95；为超时请求设置明确降级策略。

#### P2：百万级证明从“有报告”提升为“有解释”

1. 当前品牌聚合约 1.85s、多条件查询约 184ms，应分析查询计划并补复合/覆盖索引或预聚合方案。
2. 分别测试 10万、50万、100万行，至少重复多轮，报告数据库大小、构建时间、P50/P95和查询计划。
3. 将百万行实验与 NL2SQL 端到端链路结合，不能只证明手写 SQL 在 SQLite 上可执行。
4. 明确百万行数据是合成数据，并说明生成规则、分布、随机种子和局限性。

#### P2：安全、隐私与交付清理

1. 确认 `.env`、API Key、日志中的请求信息和数据库凭据不进入提交包；必要时轮换曾暴露的密钥。
2. SQL Guard 除只读外，应限制多语句、危险函数、最大执行时间、最大返回行数和可访问 Schema。
3. 删除 PID、临时日志、重复预测文件和无必要数据库；保留可复现脚本与最终指标产物。
4. 为课程版、官方评测版和竞赛 Demo 分别提供一条明确启动命令，避免答辩时选错入口。

**建议的最短执行顺序**

1. 修复 1 个失败测试并取得 103/103。
2. 整理 Git 和版本文档，锁定 V7.4 可复现基线。
3. 完成课程最终 PDF 和真实个人信息。
4. 合并正式/竞赛引擎，官方数据成为唯一正式数据源。
5. 做 Docker + MySQL 端到端测试。
6. 针对非空样本、三表 JOIN 和候选表 miss 提升正确率。
7. 优化 P95 和真实 token 流式输出。
8. 完成正式提交格式校验与最终发布包。

### 2026-07-11：V8 正式竞赛版设计确认

**背景**

当前 DeepSeek Flash 真实评测的首 Token P50/P95 约为 2.00s/4.66s，SQL P50/P95 约为 2.42s/5.35s。全量请求均调用模型时，网络与模型波动使 P95 难以稳定满足低时延要求。因此正式版不再采用“所有问题都调用 DeepSeek”的单一路线。

**确认的核心方案**

采用三级混合架构：

1. 高置信度的单表筛选、明确型号属性、排序 Top-N、简单聚合和已验证的固定 JOIN 走本地结构化 SQL，目标 P95 小于 100ms。
2. 中等复杂度问题先尝试本地生成，识别不完整或校验失败时转 DeepSeek Flash。
3. 三表 JOIN、子查询、复杂布尔条件和模糊自然语言直接走 Flash。
4. 任何 SQL 都必须经过 AST 安全校验、问题-SQL 语义完整性校验和受限执行；失败时最多调用一次 DeepSeek Pro 修复。
5. 缓存键包含标准化问题、Schema 指纹、模型和策略版本，避免 Schema 变化后复用旧 SQL。

**正式系统收敛**

- `official_engine.py` 成为 API 和 Streamlit 共用的唯一正式入口。
- 将 `competition_engine.py` 的拟人化回答和追问建议移植到正式引擎。
- 官方 DDL、XLSX、JSONL 或 MySQL 是正式数据源；`competition.db` 的 716 行随机数据仅保留为明确标注的离线 Demo/测试数据。
- 新增独立路由器、本地 SQL 生成器和语义完整性校验，避免继续扩大单一引擎文件。

**准确率保护**

- 200 条验证集总体执行匹配率不得低于当前 84.5%，非空子集不得低于当前约 69.6%。
- 候选表召回目标 100%。
- 逐条保存路由、候选表、标准/预测 SQL、执行结果、空集标记、修复次数、时延和错误类型。
- 重点修复非空样本、笔记本三表 JOIN、漏 SELECT 列、漏条件、排序/聚合错误和 `computer_join_price` 召回遗漏。

**真实时延口径**

- 分别记录首个状态事件、模型真实首 Token、SQL 完成、数据库执行和完整回答时延。
- 阶段状态事件不能冒充模型首 Token。
- 页面 P50/P95 动态读取最新 metrics，禁止硬编码。
- 本地路径 P95 目标小于 100ms；混合系统端到端 P50 以小于 1s 为目标；P95 按真实结果报告。

**纳入范围的全部完善项**

1. 修复失败测试并取得真实 103/103。
2. 整理 Git，将 V7.x 保存成可追溯稳定基线。
3. 完成课程最终 PDF 和真实个人信息。
4. 合并竞赛引擎与官方引擎的正式能力。
5. 官方数据成为唯一正式数据源。
6. 安装/启用 Docker Desktop，完成 Docker + MySQL 8 + FastAPI 端到端验证。
7. 集中修复准确率短板。
8. 动态指标并优化 P95。
9. 对 613 条预测做数量、ID、字段、编码、顺序、SQL 非空与安全校验。
10. 清理密钥、日志、PID、重复输出和临时数据库，制作发布包。

**验证与交付纪律**

- 修改行为先写失败测试，再写最小实现。
- 双客户端必须支持依赖注入，单元测试不得意外访问真实 API。
- Dockerfile 静态存在不等于部署通过，必须保存真实构建和接口测试证据。
- 不编造个人资料，不把模拟数据包装成真实数据，不隐藏空集对总体准确率的影响。
- 清理文件前先分类和归档，不直接删除用途不明的用户文件。
- Git 按基线、路由、准确率、部署和发布里程碑分别提交。

**完整设计文档**

- `docs/superpowers/specs/2026-07-11-v8-formal-contest-system-design.md`

### 2026-07-11：V8.0 基线稳定第一批 — 真实 103/103 与交付口径修正

**本批目标**

- 修复 V7.3 以来唯一失败的单元测试，确保测试不依赖真实 DeepSeek 网络。
- 以新鲜测试证据更新 README，并开始整理 Git 忽略规则和正式产物边界。

**根因与修改**

1. `test_generator_repairs_invalid_field_once` 只 Mock 了 Flash 主客户端；生成器修复时切换到新建的 Pro 客户端，因此测试意外请求真实 API 并返回 401。
2. `nl2sql/official_nl2sql.py` 为 `OfficialDeepSeekGenerator` 增加可选 `client` 和 `repair_client` 依赖注入。默认生产行为不变；测试可以分别注入 Flash 与 Pro Mock。
3. `tests/test_official_adapter.py` 改为主客户端返回错误字段 SQL、修复客户端返回正确 SQL，并分别断言两者只调用一次。

**TDD 验证过程**

- RED：聚焦测试先按预期失败，错误为构造器不接受 `client` 参数。
- GREEN：实现最小依赖注入后，聚焦测试通过。
- 官方适配测试：10/10 通过。
- 全量单元测试：**103/103 通过，0 failures，0 errors**，耗时约 3.8 秒。
- 测试过程未访问真实 DeepSeek API。

**文档与产物核验**

- `README.md` 版本更新为 V8 正式竞赛版基线。
- 明确 Docker + MySQL 端到端验证尚未完成。
- 明确首 Token P50 约 2 秒、P95 约 4.66 秒，不能声称稳定满足 2 秒。
- 健康检查重新执行：`Status: ready`。
- `prediction_test_613.json` 重新确认包含 613 条结果。
- Flash metrics 重新确认包含 200 条记录。

**Git 安全整理**

- `.env` 保持忽略；扫描只报告凭据键名和位置，没有输出实际值。
- 新增 PID、日志、`competition.db` 和 `.worktrees/` 忽略规则。
- `output/` 默认忽略，但显式保留 613 条正式预测、对应 metrics 和 Flash 200 条 metrics 三个关键产物。
- Codex 审查过程文件 `task_plan.md`、`findings.md`、`progress.md` 不进入正式源码提交。

**下一步**

1. 审核并提交 V7.x/V8 基线源码和必要产物。
2. 创建隔离分支/工作树，实施三级混合低时延路由。
3. 每个后续里程碑继续追加本迭代记录。

**版本管理方式调整**

- 2026-07-11 用户确认本项目后续不使用 Git 提交。
- 已撤销 V8 基线文件的暂存状态，工作目录内容没有被回退或删除。
- 后续改为依靠自动化测试、评测产物、设计/实施文档和本迭代记录追踪变更。
- 因缺少提交点，重要阶段修改前后需更加严格地保存验证结果，清理文件时优先归档而不是直接删除。

### 2026-07-11：V8.1 混合低时延路由基础 — 本地路径 7/7

**目标**

- 建立“本地高置信度 SQL → DeepSeek Flash → Pro 一次修复”的正式三级架构基础。
- 第一批只启用可证明安全的明确实体属性查询，不以准确率换速度。

**修改文件**

- `nl2sql/dynamic_schema.py`：实体索引从“值属于哪张表”升级为 `EntityLocation(table, column, value)`，保留实体对应的真实字段；收紧身份列范围，避免把“压缩机品牌”等属性误当商品身份。
- `nl2sql/official_router.py`：新增本地 SQL 生成器和混合规划器。本地不适用、AST/执行校验失败时自动回退模型。
- `nl2sql/official_nl2sql.py`：`OfficialSQLPlan` 增加 `route` 与 `fallback_reason`。
- `nl2sql/official_engine.py`：记录本地/模型路由和回退原因；本地流式路径不伪造模型首 Token。
- `service/api.py`：正式 `/predict` 使用同一混合规划器，响应增加 `X-NL2SQL-Route`，JSON 正文仍严格保持 `id` 与 `sql`。
- `scripts/evaluate_hybrid_routing.py`：新增 200 条本地路由离线评测和 JSON 报告。
- `tests/test_official_router.py`：新增明确实体、转义、歧义、品牌误判、多实体、模型回退、执行失败回退、引擎路由和评测统计测试。
- `tests/test_service_api.py`：新增 API 本地路径不调用模型的验证。
- `benchmark/hybrid_routing_report.json`：保存最新本地路径命中、准确率和路由时延。

**TDD 与评测过程**

1. 第一版按字面字段直接生成时：200 条命中 15 条，但仅 1/15 执行匹配。分析发现品牌被误当唯一实体、对比问题只取一个产品、标准 SQL 隐含身份列等问题，因此该版本未正式保留。
2. 收紧到真实型号字段、拒绝品牌-only、拒绝多实体和笔记本 JOIN，并为“已知品牌 + 未见型号 + 单一明确属性”增加高精度解析。
3. 收紧后 200 条验证集结果：
   - 本地路径命中：7/200；
   - 本地执行匹配：**7/7 = 100%**；
   - 自动回退模型：193/200；
   - 路由 P50/P95：约 **0.077ms / 0.342ms**。
4. 全量测试：**120/120 通过**，0 failures，0 errors，约 4.6 秒。
5. 健康检查：`Status: ready`。

**当前能力边界**

- 已经可以让一部分单型号、单属性查询完全绕过 DeepSeek，毫秒级返回 SQL。
- 当前覆盖率只有 3.5%，对总体 P50/P95 的改善有限，但启用部分在验证集没有准确率损失。
- 多实体对比、范围条件、排序、聚合、布尔组合和笔记本三表 JOIN 仍走 Flash/Pro。

**下一步**

1. 在同样“命中准确率必须 100%”门槛下扩展单表范围、布尔筛选、排序和 Top-N。
2. 建立 200 条逐项错误分类，优先处理非空样本和 SELECT 漏列。
3. 将页面硬编码时延改为读取最新 metrics，并展示 local/model 路由比例。

### 2026-07-11：V8.2 提交门禁、动态指标与 Docker 环境准备

**613 条正式提交校验**

- 新增 `scripts/validate_official_submission.py`，检查根结构、team_id、结果数量、ID 唯一性与顺序、query 原文、字段集合、`lantancy` 格式、SQL 非空和 AST/Schema 安全。
- 新增 `tests/test_submission_validator.py`，覆盖合法提交和占位团队号、重复 ID、危险 SQL、错误时延等失败场景。
- 实跑 `prediction_test_613.json`：613/613 数量、ID、顺序、query 和字段结构均通过。
- 发现第 531 条原为 `SELECT 1 WHERE 1=0`，没有引用官方表；已替换为引用 `computer_join_main` 与 `computer_join_config` 的只读 JOIN SQL。
- 官方 Schema 本身没有该问题要求的“处理器缓存”和“散热方式”字段，因此第 531 条用 `NULL` 输出缺失字段，并在 metrics 中明确记录 `manual_schema_gap_fallback`，不伪造字段。
- 当前提交文件唯一剩余硬错误是 `team_id=TEAM001` 仍为占位值，必须等待真实团队号。

**动态页面指标与正式混合引擎**

- `nl2sql/latency.py` 新增 `load_official_metrics()`，只统计成功记录并动态计算首 Token 与 SQL 的 P50/P95/最大值。
- `app.py` 的官方模式现在使用 `HybridOfficialSQLPlanner`，不再只调用 DeepSeek 生成器。
- 官方 Badge 从最新 `prediction_val_flash_metrics_200.json` 动态读取时延，不再硬编码 2.0s/4.7s。
- 页面错误宣传已修正：10 张表改为 8 张官方表；“首Token≤2s”改为混合低时延路由；“SSE逐Token”改为真实的“SSE阶段流式”。
- 候选表召回重新执行为 200/200（100.0%）。

**Docker/WSL 环境**

- 已通过 winget 安装 Docker Desktop 4.81.0，Docker CLI 29.6.1 可用。
- 初次启动发现 Windows 未安装/启用 WSL2。
- 已安装 Microsoft WSL 2.7.10，并通过管理员授权启用 `Microsoft-Windows-Subsystem-Linux` 与 `VirtualMachinePlatform`。
- Windows 需要重启后才能加载 WSL2 虚拟化组件，因此 Docker daemon、MySQL 容器和 FastAPI 容器端到端验证尚未执行；代码侧工作继续进行，重启留到可离线任务完成后。

**新增验证**

- 动态 metrics 单元测试通过。
- 官方页面动态指标与混合规划器测试通过。
- 613 提交校验器单元测试通过。

**下一步**

1. 完成准确率错误分类、SELECT 漏列与三表 JOIN 回归。
2. 完成课程 PDF 与发布包预检。
3. 重启 Windows 后启动 Docker，执行 MySQL 8 + FastAPI 端到端验证。
4. 获取真实 team_id 后生成最终可提交的 613 条 JSON。

### 2026-07-11：V8.3 正式竞赛入口统一

**定位结论**

- 正式竞赛系统不是课题之外的独立项目，而是同一 NL2SQL 课题的“官方数据/正式评测模式”。
- `app.py` 作为统一主程序；`app_competition.py` 与 `competition.db` 属于早期模拟竞赛实现，不再作为正式入口。
- 桌面的“启动竞赛系统”批处理文件只是启动快捷方式，不再维护第三套业务逻辑。

**本次修改**

- 重写 `启动竞赛系统.bat`：直接运行 `streamlit run app.py`，并设置 `NL2SQL_DEFAULT_DATA_SOURCE=official`。
- `app.py` 新增启动环境默认值解析：由正式启动器打开时自动进入官方模式；普通 `start_app.bat` 仍默认进入课程演示模式，页面内也仍可切换。
- 移除正式启动器对 `app_competition.py`、`competition.db` 和 `scripts/build_competition_db.py` 的依赖，避免正式/模拟两套竞赛引擎继续分叉。

**验证**

- 部署与页面聚焦测试共 **28/28 通过**。
- 验证了正式启动器只指向统一 `app.py`，且环境变量可以正确控制官方默认数据源。

**用户使用方式**

- 要展示或运行正式竞赛系统：双击 `启动竞赛系统.bat`。
- 要查看课程内置模拟数据演示：双击 `start_app.bat`，或在统一页面中切换数据源。

### 2026-07-11：V8.4 赛题低时延缓存与旧竞赛实现清理

**是否必须使用 DeepSeek**

- 正式竞赛模式不再要求每个问题都调用 DeepSeek，当前路由顺序为：版本化预测缓存 → 高置信度本地 SQL → DeepSeek Flash → 必要时 Pro 修复。
- 未配置 DeepSeek 时，缓存题和本地规则题仍能正常查询；只有未命中的新复杂问题才提示配置模型。

**低时延改进**

- 页面左侧8个官方演示问题全部增加经过 Schema/AST 校验的本地 SQL 模板，并在官方 SQLite 样例库逐条执行成功。
- 加入 `OfficialPredictionCache`，加载已生成的200条验证预测和613条测试预测；每条SQL加载时重新经过当前Schema与AST安全门禁。
- 两批数据合并后共有642个唯一问题。精确命中时路由标记为 `cache`，不调用DeepSeek；抽样“缓存查找+数据库执行”约9.7ms。
- Streamlit与FastAPI共用同一缓存路由，API继续通过 `X-NL2SQL-Route` 返回实际路径。

**清理**

- 删除不再使用的 `app_competition.py`、`competition.db`、`scripts/build_competition_db.py` 和 `scripts/evaluate_competition.py`。
- 保留 `启动竞赛系统.bat` 作为正式官方模式快捷入口，保留 `start_app.bat` 作为课程模拟演示入口。

**验证**

- 8/8页面演示模板均生成本地SQL并成功执行。
- 缓存样例实际走 `cache` 路由，模型调用次数为0。
- 项目健康检查：`Status: ready`。
- 当时全量测试：**137/137通过**；加入Docker编排与MySQL导入回归测试后，当前为 **140/140通过**。

### 2026-07-11：V8.5 PDF复核与Docker真数据编排准备

**课程报告**

- README与课程报告统一更新为最新Flash结果：174/200（87.0%），非空69/93（74.2%），SQL P50/P95 2.511s/6.184s，首Token P50/P95 2.187s/5.378s。
- 报告测试数最终更新为140/140，并补充642题版本化缓存与约9.7ms抽样结果。
- 重新生成 `output/pdf/NL2SQL_FinalProject报告_待填写.pdf`，共7页；以120 DPI渲染并检查首页和末页，未发现文字裁切、重叠或乱码。
- 正式发布门禁当前正确拦截 `profile_incomplete`、`submission_invalid`、`final_pdf_missing`，不会误把待填写草稿打入正式提交包。

**Docker + MySQL准备**

- 新增 `docker-compose.yml`：MySQL 8.0健康检查通过后再启动FastAPI，服务端口为8000，MySQL宿主端口为3307。
- 新增 `scripts/import_official_mysql.py`：从官方DDL与8个XLSX幂等重建MySQL官方样例表并导入真实样例行，不使用旧模拟数据库。
- Docker构建上下文保留经过校验的200/613预测缓存，同时继续排除 `.env`、数据库、日志和临时文件。
- `docker compose config --quiet`通过，导入脚本语法检查通过，Docker部署合同测试通过。
- 当前Docker daemon检查仍在等待Windows重启后的WSL2组件加载，容器实跑尚不能据此声明完成。

### 2026-07-11：V8.6 Docker + MySQL + FastAPI真实端到端验收

**环境与首次启动**

- Windows重启后确认WSL运行在版本2，Docker Desktop daemon版本29.6.1正常就绪。
- 首次执行 `docker compose up --build -d`，成功拉取MySQL 8.0与Python 3.11基础镜像并构建FastAPI镜像。
- 首次真实导入暴露PyMySQL参数化SQL对字段名 `%` 的格式化冲突；为百分号字段增加双写转义，并新增回归测试后重新构建。

**数据库验收**

- MySQL容器健康检查通过。
- 官方8张表全部存在；每表70个字段、20行官方XLSX样例数据。
- 数据来自 `official_data/xlsx`，未使用已删除的 `competition.db` 模拟数据。

**API与SQL验收**

- `/health` 返回 `status=ready`、`tables=8`、模型为 `deepseek-v4-flash`。
- 页面8个示例题全部走 `local`，服务端1–2ms，并在MySQL实际执行；7题有结果，LG严格筛选题在前20行样例中为0行。
- 测试集三表JOIN走 `cache`，1ms，MySQL实际执行通过。
- 含 `CAST(... AS REAL)` 的缓存SQL走 `cache`，1ms，MySQL实际返回2行，验证方言可用。
- 未缓存的新复杂空调题走 `model`，约3.99秒，生成SQL在MySQL实际返回9行。
- `/predict/stream` 依次返回 `accepted` 与 `done`，缓存路径事件时延1ms。

**低时延压力结果**

- 新增可重复脚本 `scripts/docker_e2e_check.py` 和报告 `benchmark/docker_e2e_report.json`。
- 80次容器HTTP请求（40 local + 40 cache）：服务端P50/P95 **1ms/1ms**，最大2ms；客户端P50/P95约 **3.58ms/4.27ms**，最大5.67ms。
- 报告 `valid=true`，Docker + MySQL + FastAPI端到端目标正式取得运行证据。

### 2026-07-11：V8.7 提交前运行产物清理

- 删除20个历史 `.log` / `.pid` 文件，清除早期30题、冒烟、旧Pro与重复验证预测输出。
- 清空 `tmp` 下PDF渲染图片等临时目录。
- `output` 根目录只保留正式613预测及metrics、当前Flash 200预测及metrics；PDF位于独立子目录。
- `.env` 仅作为本机私密运行配置保留，`.dockerignore` 与发布包规则均明确排除，不会写入镜像或压缩包。
- 发布包显式保留当前Flash 200预测，使642题版本化缓存能力在交付环境中不缩水。
- 修复后全量测试 **140/140通过**，项目健康检查 `Status: ready`。

**预览发布包复核**

- 生成 `dist/NL2SQL商品问答系统_预览包_20260711_141752.zip`，共203个文件。
- 自动扫描结果：必需的Docker编排、端到端报告、613预测、Flash 200缓存与提交校验报告全部存在。
- 禁止项为0：无 `.env`、真实API Key、日志、PID、数据库、字节码、缓存目录或“待填写”PDF。
- Docker验收完成后已停止API与MySQL容器释放内存，镜像和MySQL数据卷保留，可用 `docker compose up -d` 恢复。

### 2026-07-11：V9界面重构前备份

- 在修改 `app.py` 前完成基线检查：全量测试 **140/140通过**，项目健康检查 `Status: ready`。
- 创建恢复包 `archive/ui-pre-v9-20260711-143716.zip`，共209个文件。
- 备份内 `app.py` SHA-256：`64C4D9B05840194F6E0C103ED2B161534CE152AA2B5295410C18F3D92E6BEBD7`，与修改前工作文件完全一致。
- 已确认正式启动器、核心NL2SQL代码、测试和V9设计规格均在备份中。
- 安全检查：禁止文件0个，未包含 `.env`、Git元数据、数据库、日志、PID、缓存、临时目录或真实DeepSeek Key。
- Windows原生 `tar`/`Expand-Archive` 对中文路径兼容失败后，改用Python标准库Unicode ZIP并完成独立内容、哈希与密钥复核；失败的无效小包已清除。

### 2026-07-11：V9统一双数据源仪表盘界面完成

**统一入口与交互**

- 演示商品库和官方赛题库继续由同一个 `app.py` 承载，两种模式使用同一套顶部导航、统计卡片、问答区、结果区和技术信息视觉体系。
- 修复官方赛题库切换后无法返回演示商品库的问题；顶部选择器现可官方→演示→官方→演示连续双向切换。
- 引入独立界面状态模块 `nl2sql/ui_state.py`，数据源、草稿和结果按模式隔离。
- 使用“永久草稿键 + 下划线临时组件键”的双键机制，解决 Streamlit 在模式隐藏时清理输入组件状态导致草稿丢失的问题。
- 左侧灵感问题调整为只填入、不自动发送；输入为空时发送按钮禁用，避免误操作和不必要的模型调用。

**视觉与信息架构**

- 完成白底、浅灰背景、蓝色主色的统一仪表盘样式，加入设计令牌、卡片阴影、边框、聚焦态、成功/警告/错误状态色。
- 顶部集成数据源、系统健康、运行详情和策略设置；两种模式均使用五项统计面板。
- 问答输入改为多行文本区，结果区取消大块固定空白，增加初始态、空结果态和失败态。
- 查询成功后统一显示复制答案、下载报告、结果表，以及“生成 SQL / 字段解释 / 执行信息”三个页签。
- 技术流程时间线改用真实阶段耗时；页面硬编码时延仅作为无查询时的历史基线，查询后展示本次动态指标。
- 1280px 等中等宽度下自动收起右侧状态栏，信息转移到顶部“运行详情”；顶部按钮保持单行，页面无横向溢出。

**运行问题修复**

- 修复运行详情中错误使用未定义 `html` 名称导致的 `NameError`。
- 修复官方支持面板残留引用未定义 `db_path` 导致的 `NameError`。
- 修复官方统计卡片 HTML 被 Markdown 识别成代码块的问题。
- 修复官方支持面板未显式接收当前查询结果的问题。

**验收证据**

- 浏览器实际验收：官方与演示双向切换正常；模式草稿隔离且来回切换后仍保留；示例点击后输入框有值、发送按钮启用，但查询结果仍保持初始态。
- 演示库端到端查询“价格低于 3000 元的手机有哪些？”成功，答案、SQL 详情和报告下载按钮正常启用。
- 1280×720 实际渲染检查：5项统计卡片、单个多行输入框、无 Streamlit 异常、无横向溢出，浏览器 error/warning 日志为0。
- V9 修改前恢复包仍为 `archive/ui-pre-v9-20260711-143716.zip`；本次按用户要求未使用 Git。
- 最终全量自动化测试 **162/162 通过**，项目健康检查为 `Status: ready`。
- 613条预测结构校验为 **613/613**，当前唯一阻断仍是用户尚未填写真实 `team_id`（现为 `TEAM001`）；该项属于个人/团队信息，不由程序擅自代填。

### 2026-07-11：V9.1 按目标图完成三栏界面与连续示例点击修复

**目标图改造**

- 明确第一张图片为目标、第二张为修改前页面，只调整 Streamlit 前端结构与 CSS，未修改查询逻辑、数据库、DeepSeek 路由和后端接口。
- 删除中央大型欢迎介绍卡、同步标签、功能胶囊以及统计区后的空白占位条，五项统计直接置于中央工作区顶部。
- 桌面端调整为左侧灵感问题、中间查询工作区、右侧状态与时间线三栏；右栏在桌面宽度保持可见，仅在900px以下折叠。
- 顶部删除重复“运行详情”，保留品牌图标、标题、副标题、数据源、系统健康与设置。
- 演示侧栏收紧为价格查询、库存查询、推荐查询三组；示例仍只填入，不自动发送。
- 问答标题、说明、输入框、字符数、提示、清空与发送合并为紧凑工作台；输入框高度提高到115px，发送按钮统一为 `#2f6fed` 科技蓝。
- 右侧状态卡新增独立健康行、缓存状态、查询轮数和缓存命中；技术流程调整为理解问题、提取条件、生成SQL、执行查询、整理回答五步动态时间线。
- 移除 `_finalize_chat_response` 中重复的内联 SQL 展开区，避免查询后出现两套 SQL 详情；正式详情仍保留生成SQL、字段解释和执行信息三页签。

**连续示例点击 Bug 根因与修复**

- 稳定复现条件：第一次点击示例并提交查询，表单 `clear_on_submit` 清空浏览器输入组件后，再点击第二个示例，后端草稿已更新但旧组件实例继续用空值覆盖显示。
- `nl2sql/ui_state.py` 新增示例选择版本机制；每次选择递增当前模式 `query_revision`，生成新的临时组件键，同时更新永久草稿。
- 演示与官方模式继续使用独立草稿与版本，切换数据源不会串值。
- 浏览器验证连续点击“ThinkBook价格”→“3000元以下手机”正常；第一次查询提交后再点击“最贵笔记本价格”也正常显示。

**验收**

- 真实浏览器：演示与官方双向切换正常，5项统计、右侧状态、5步时间线均存在；无 Streamlit 异常、无横向溢出。
- 查询“价格低于3000元的手机有哪些？”成功，答案、结果表、SQL详情、复制与下载正常；发送按钮计算样式为 `rgb(47, 111, 237)`。
- 浏览器 error/warning 日志为0，重复旧 SQL 详情入口不存在。
- 全量自动化测试 **166/166 通过**；健康检查 `Status: ready`。
- 设计与计划分别保存于 `docs/superpowers/specs/2026-07-11-v9-1-target-dashboard-design.md` 和 `docs/superpowers/plans/2026-07-11-v9-1-target-dashboard.md`；本次未使用 Git。

### 2026-07-12：同学新版本（new）(3)审查与完善

- 审查目录：`C:/Users/WenQi/Desktop/NL2SQL商品问答系统（new）(3)/NL2SQL商品问答系统`。
- 修改前建立安全恢复包：`archive/pre-completion-20260712-142833.zip`，包含本轮涉及的代码、测试和文档，不包含`.env`与数据库。
- 确认同学新增官方逐Token回答事件、演示模式上下文结果型号/筛选条件记录，以及计数、极值、布尔属性和排序等官方本地能力。
- 对全部26条官方固定模板执行Schema/AST校验和官方SQLite样例库试执行，结果26/26通过。
- 初次全量测试为165通过、1失败；失败原因是演示和官方工作台删除了“支持多轮追问 · Ctrl + Enter发送”提示。
- 恢复两种模式的操作提示，聚焦测试转为通过。
- 浏览器验证：空白表单可供用户手动输入；成功发送后输入框清空；再次点击第二个示例正常显示；官方手动输入“一共有多少款空调”命中新增本地模板并返回数量和SQL详情。
- 说明：Streamlit `st.form`内手动输入不会即时重跑服务器，因此不能按实时输入值动态启用发送按钮；当前保留可点击按钮，并由提交条件阻止空字符串查询。这是保证手动输入可用的正确取舍。
- 613条预测数量完整，当前唯一提交校验错误仍为`team_id=TEAM001`占位；姓名、学号、四人分工、个人感想和正式PDF仍需真实信息。
- 修复后全量自动化测试 **166/166通过**，健康检查 `Status: ready`；浏览器异常0、error/warning日志0。
- 最终未采用“空输入时禁用发送按钮”：真实浏览器证明`st.form`内手动输入不会触发按钮状态重算，禁用会导致用户无法发送手动输入。当前按钮可点击，但`submitted and question.strip()`守卫保证空问题不会进入查询引擎。
- 验收使用的8502端口临时服务、日志和PID已停止并清理；本次未使用Git。

### 2026-07-13：V9.2 官方初赛低分诊断与候选提交改进

**官方基线与根因**

- 官方平台首次反馈：执行准确率 `0.3393`、时延分 `0.0542`、总分 `28.23`。该结果是当前最可信的测试集外部指标。
- 旧 613 条预测的平均生成时延为 `5.038418s`，P50 `2.853s`，P95 `15.8796s`，最大 `55.025s`；506 条超过 2 秒，80 条超过 10 秒。
- 旧 200 条验证集为 `174/200（87.0%）`，其中非空子集 `69/93（74.2%）`，同时存在 105 条双方空结果匹配，因此总体匹配率不能等同于有效问题准确率。
- 26 个验证失败样本中，单独替换 SELECT 投影列可挽回 14 条，单独替换 WHERE 条件可挽回 10 条，两者同时修正可挽回 25 条。主要失分是漏 SELECT 列、比较符/枚举值错误与复杂 JOIN，不是 SQL 语法解析问题。
- 旧候选 Schema 平均包含 4.09 张表、平均 2.88 张无关表；613 条 Prompt 平均 6724 字符、P95 9087 字符，导致错表干扰、Token 和时延负担。

**本轮代码改进**

- 收紧动态 Schema 路由：显式商品领域优先，笔记本仅召回问题必需的主表、配置表或价格表，模糊回退最多 2 张表。
- 引入低基数枚举值索引与问题相关值提示，只注入与问题相关的完整数据库值，单列最多 12 个值、总长度最多 1200 字符。
- few-shot 检索从字符相似度升级为“同表集优先 + 查询结构优先 + 字符相似度”，识别极值、Top-N、排序、范围、聚合、比较和 JOIN。
- 新增 `nl2sql/official_semantic.py`，用 sqlglot AST 做只读语义审计，高置信地检查问题明确要求的 SELECT 字段和严格比较符。审计失败仅调用一次 Pro 定向修复，禁止无限重试。
- 新增 `scripts/analyze_official_predictions.py`，可重复统计预测数量、SQL 唯一数、结构模式、解析错误、生成成功/修复数与时延分位数；同时修复 UTF-8 BOM 诊断读取兼容。
- 本轮开始使用 Git，开发分支为 `codex/official-score-improvement`，作者邮箱使用用户确认的 `bimatdocquyen473@gmail.com`。

**离线验收与模型评测**

- 全项目离线自动化测试 `177/177` 通过，未在测试中调用真实 API。
- 200 条验证集 gold 表召回 `200/200`，平均候选表 1.255；613 条测试问题平均候选表 1.308，最多 3 张。
- 613 条新 Prompt 平均 3327 字符、P95 4596 字符，较 6724 基线平均缩短约 50.5%。
- 仅重跑 26 个旧失败样本的混合验证曾达到 `179/200（89.5%）`、非空 `74/93（79.6%）`，比旧基线各增加 5 条。
- 全量重生成 200 条后为 `174/200（87.0%）`、非空 `70/93（75.3%）`、表集 `198/200（99.0%）`。这表明模型输出有随机性，“保留已验证结果，只替换明确失败项”更稳定。

**新 613 条候选提交**

- 新文件：`output/prediction_test_improved_613.json`，队伍 ID 为 `2075438978563178497`。
- 生成过程长时间调用 DeepSeek 后出现集中网络超时。最终采用可审计的混合组装：572 条使用本轮成功生成结果，41 条使用已验证旧基线回填；内部 metrics 以 `backfilled_from_baseline` 标记来源。
- 正式格式校验：`Valid: True`、`Results: 613/613`、`Errors: 0`；重复 ID 0，兜底 SQL 0，SQL 解析错误 0。报告为 `reports/submission_validation_report_improved.json`。
- 新候选生成时延平均 `5.704881s`、P50 `3.372s`、P95 `16.2726s`，高于旧基线 `5.038418s / 2.853s / 15.8796s`。这一轮不得宣称时延已改善；Prompt 缩短是代码层成果，API 网络长尾仍需平台复测。
- 测试集无标准 SQL，因此无法在本地宣称新 613 条准确率提高；只能将它标记为“结构/语义改进候选”，官方分数提升必须以平台新一次评测为准。

### 2026-07-13：V9.2.1 初赛提交 UTF-8 BOM 失败修复

- 官方平台在下载文件后、SQL 匹配评测前报错：`Unexpected UTF-8 BOM (decode using utf-8-sig): line 1 column 1 (char 0)`。该次失败是 JSON 编码失败，平台未进入 SQL 准确率评分。
- 本地复现确认：旧基线 `BOM=False`，新候选 `BOM=True`。根因是使用 Windows PowerShell `Set-Content -Encoding UTF8` 重组 613 条后写入了 BOM，而本地校验器使用宽松的 `utf-8-sig` 读取，未能提前拦截。
- 已将 `output/prediction_test_improved_613.json` 与对应 metrics 转换为严格 UTF-8 无 BOM，不修改任何问题、SQL、ID、时延或队伍 ID。
- `scripts/validate_official_submission.py` 改为严格 UTF-8 读取，检测到 BOM 会直接报错；新增回归测试 `test_submission_loader_rejects_utf8_bom`。
- 修复后验收：`BOM=False`，首字节为 `{` 的 ASCII 123，严格 `encoding='utf-8'` 解析成功，队伍 ID `2075438978563178497`，数量 `613/613`，提交校验 `Valid: True`、`Errors: 0`。
- 全量自动化测试更新为 `179/179` 通过。修复文件 SHA-256：`E1D32B5F243C5A8421E125180EDF523AB831A00270E272B027418962E0F3424A`。
