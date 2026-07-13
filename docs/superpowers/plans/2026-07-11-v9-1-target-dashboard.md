# V9.1 Target Dashboard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将当前 Streamlit 页面改成目标图的紧凑三栏仪表盘，并修复连续点击左侧示例后输入框不更新的问题。

**Architecture:** 保留现有查询、结果与后端函数，仅重组 `app.py` 的渲染顺序和 CSS。示例点击状态由 `nl2sql/ui_state.py` 提供可测试的永久草稿、临时组件键和选择版本同步。

**Tech Stack:** Python 3.11、Streamlit、HTML/CSS、unittest、应用内浏览器。

---

### Task 1: 连续示例点击状态同步

**Files:**
- Modify: `nl2sql/ui_state.py`
- Modify: `app.py`
- Test: `tests/test_ui_state.py`
- Test: `tests/test_app_ui.py`

- [ ] 写入失败测试：连续调用示例选择函数时，永久草稿、临时组件值和选择版本均更新。
- [ ] 运行 `python -m unittest discover -s tests -p test_ui_state.py -v`，确认新测试因同步机制缺失而失败。
- [ ] 实现 `select_example_question(state, source, question)`，统一更新当前模式草稿、临时组件值、聚焦标记和递增版本。
- [ ] 让 `render_sidebar` 只调用该函数，不触发查询。
- [ ] 重跑两个 UI 测试文件，确认通过。

### Task 2: 删除欢迎卡和空白占位条

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_ui.py`

- [ ] 写入失败结构测试：主流程不再调用演示/官方大型 hero 渲染，统计区与工作台之间不存在空白装饰块。
- [ ] 运行 UI 测试观察预期失败。
- [ ] 调整 `main`、`render_data_badges`、`render_official_badges` 和工作区渲染顺序，使统计卡直接成为中央首项。
- [ ] 运行 UI 测试确认通过。

### Task 3: 顶部与宽屏三栏布局

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_ui.py`

- [ ] 写入失败测试：顶部只含数据源、健康与设置；桌面宽度右栏保持可见；主容器不设窄最大宽度。
- [ ] 运行测试确认失败。
- [ ] 重构 `render_app_header`，移除顶部运行详情并压缩高度。
- [ ] 修改 V9.1 CSS：全宽主容器、白色导航、紧凑侧栏、桌面右栏约 280px，仅小屏折叠。
- [ ] 运行 UI 测试确认通过。

### Task 4: 合并问答工作台卡片

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_ui.py`

- [ ] 写入失败测试：标题、说明、输入、字符数和操作区使用同一工作台容器；标题区不再显示轮数/缓存胶囊。
- [ ] 调整演示与官方工作区结构，字符数从说明文字中分离，输入高度设为 115px。
- [ ] 统一清空/发送按钮尺寸和禁用态。
- [ ] 运行 UI 测试确认通过。

### Task 5: 结果区、右栏和响应式精修

**Files:**
- Modify: `app.py`
- Test: `tests/test_app_ui.py`

- [ ] 写入失败测试：右栏状态含缓存与轮次，时间线保留真实耗时，总耗时突出；结果区保留复制、下载和 SQL 三页签。
- [ ] 精修结果表、对话气泡、状态卡、时间线、卡片间距、圆角与阴影。
- [ ] 增加 1200px、900px 响应式规则，宽屏保持右栏，中屏压缩，小屏下移/收起。
- [ ] 运行全量 `python -m unittest discover -s tests -v`。

### Task 6: 真实页面验收与记录

**Files:**
- Modify: `README.md`
- Modify: `C:/Users/WenQi/Desktop/NL2SQL项目审查与迭代记录（new）(2).md`

- [ ] 启动真实 Streamlit 页面并检查无异常、无横向溢出。
- [ ] 连续点击三个不同示例，再重复点击其中一个，确认输入框每次更新且未自动发送。
- [ ] 验证官方/演示双向切换与独立草稿。
- [ ] 完成一次真实演示查询，检查回答、表格、SQL、下载和动态时间线。
- [ ] 运行全量测试与健康检查，记录准确数量。
- [ ] 更新 README 与迭代记录；不使用 Git。
