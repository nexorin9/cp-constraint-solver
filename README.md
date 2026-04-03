# 临床路径偏差约束求解器（CP-Constraint-Solver）

将临床路径约束（步骤、时限、互斥关系）建模为约束满足问题（CSP），读取 HIS 医嘱数据，对每个患者计算路径约束满足度，输出偏差变量组合及归因说明。

**适用场景**：信息科集成与接口契约验证、临床路径质控、医保对账「差异叙事」、科室运营管理等。

## 功能特性

- **约束建模**：将临床路径步骤、时限、互斥关系转换为 OR-Tools CP-SAT 模型
- **满足度评分**：计算 0-100 的约束满足度得分
- **偏差归因**：找出违反的约束集合，输出最小冲突集（MCS）用于归因
- **CLI 工具**：支持单患者分析、批量分析、汇总报表
- **可视化**：甘特图展示计划时间窗 vs 实际执行，雷达图展示多维度满足度
- **Web 应用**：Streamlit 交互式界面，支持上传 YAML 路径定义和 CSV 执行数据

## 技术栈

- Python 3.10+
- OR-Tools（CP-SAT 约束求解）
- Pandas（数据处理）
- Streamlit（Web 界面）
- Matplotlib / Plotly（可视化）
- Pydantic（数据验证）
- Click（CLI 框架）

## 项目结构

```
cp-constraint-solver/
├── src/
│   ├── __init__.py
│   ├── models.py              # 数据模型（PathStep、PathDefinition、PatientExecution）
│   ├── config_loader.py       # YAML/JSON 路径定义加载器
│   ├── simulator.py           # 模拟数据生成器
│   ├── csp_builder.py         # CP-SAT 约束模型构建器
│   ├── solver.py              # 约束求解器
│   ├── explainer.py           # 归因解释生成器
│   ├── cli.py                 # Click CLI 主入口
│   ├── app.py                 # Streamlit 主页面
│   ├── adapters/              # 数据适配器
│   │   ├── csv_adapter.py     # CSV 读取适配器
│   │   └── db_adapter.py      # SQLite 数据库适配器
│   ├── visualizers/           # 可视化模块
│   │   ├── gantt.py           # 甘特图
│   │   └── radar.py           # 雷达图
│   └── app_pages/             # Streamlit 多页面
│       ├── patient_detail.py  # 患者详情页
│       └── batch_compare.py   # 批量对比页
├── data/                      # 示例数据
│   ├── pathway_appendectomy.yaml     # 急性阑尾炎路径
│   ├── pathway_cholecystectomy.yaml  # 胆囊切除术路径
│   ├── executions_normal.csv         # 正常执行记录
│   ├── executions_with_deviations.csv # 含偏差记录
│   ├── patients_multi.csv            # 多路径患者数据
│   └── schema.md                     # 路径定义格式说明
├── tests/                     # 单元测试
├── requirements.txt           # Python 依赖
├── README.md                  # 本文档
└── buymeacoffee.png          # 打赏二维码
```

## 安装

### 环境要求

- Python 3.10 或更高版本
- Windows / Linux / macOS

### 安装步骤

```bash
# 克隆或下载项目后，进入项目目录
cd cp-constraint-solver

# 创建虚拟环境（推荐）
python -m venv venv
source venv/bin/activate  # Linux/macOS
# 或 venv\Scripts\activate  # Windows

# 安装依赖
pip install -r requirements.txt
```

### 依赖说明

| 包名 | 版本 | 用途 |
|------|------|------|
| ortools | >=9.4.0 | CP-SAT 约束求解引擎 |
| streamlit | >=1.28.0 | Web 界面框架 |
| pandas | >=2.0.0 | 数据处理 |
| pyyaml | >=6.0 | YAML 配置解析 |
| matplotlib | >=3.7.0 | 甘特图绘制 |
| plotly | >=5.18.0 | 雷达图绘制 |
| pytest | >=7.4.0 | 单元测试框架 |
| pytest-cov | >=4.1.0 | 测试覆盖率 |
| pydantic | >=2.0.0 | 数据验证 |
| click | >=8.1.0 | CLI 框架 |

## CLI 使用

### 查看帮助

```bash
python -m src.cli --help
```

输出：
```
Usage: python -m src.cli [OPTIONS] COMMAND [ARGS]...
  临床路径偏差约束求解器 CLI

Options:
  --help  Show this message and exit.

Commands:
  analyze  分析单个患者的路径约束满足度
  batch    批量分析多个患者的路径约束满足度
  report   生成路径执行质量汇总报表
```

### 单患者分析

分析指定患者的路径约束满足度：

```bash
python -m src.cli analyze \
  --pathway data/pathway_appendectomy.yaml \
  --data data/executions_normal.csv \
  --patient-id P2001 \
  --output output/analysis.json
```

**参数说明**：

| 参数 | 必填 | 说明 |
|------|------|------|
| `--pathway` | 是 | 路径定义 YAML 文件路径 |
| `--data` | 是 | 患者执行记录 CSV 文件路径 |
| `--patient-id` | 是 | 要分析的患者 ID |
| `--output` | 否 | 输出文件路径（JSON 格式），默认输出到控制台 |
| `--verbose` | 否 | 显示详细日志 |

**输出示例**：

```json
{
  "patient_id": "P2001",
  "pathway_id": "appendectomy",
  "pathway_name": "急性阑尾炎临床路径",
  "satisfaction_score": 100.0,
  "feasible": true,
  "total_violations": 0,
  "violations": [],
  "summary": "该患者的路径执行完全符合约束规范，得分 100.0 分。"
}
```

### 批量分析

批量分析多个患者的路径约束满足度：

```bash
python -m src.cli batch \
  --pathway data/pathway_appendectomy.yaml \
  --data data/executions_with_deviations.csv \
  --output output/batch_results.json
```

**参数说明**：

| 参数 | 必填 | 说明 |
|------|------|------|
| `--pathway` | 是 | 路径定义 YAML 文件路径 |
| `--data` | 是 | 患者执行记录 CSV 文件路径 |
| `--output` | 是 | 输出目录路径（会生成 results.json 和 summary.txt） |
| `--verbose` | 否 | 显示详细日志 |

**输出文件**：

- `results.json`：每个患者的详细分析结果
- `summary.txt`：汇总统计报表

### 生成汇总报表

基于批量分析结果生成汇总报表：

```bash
python -m src.cli report \
  --pathway data/pathway_appendectomy.yaml \
  --data output/batch_results.json \
  --output output/report.txt
```

**报表内容**：

- 患者执行概况统计
- 得分分布（优秀/良好/一般/较差）
- 偏差类型分布（超时/跳步/互斥违反/顺序违反）
- 低分患者 TOP 5
- 整改建议汇总

## Streamlit 应用

### 启动应用

```bash
# 在项目根目录下执行
streamlit run src/app.py

# 或指定端口
streamlit run src/app.py --server.port 8502
```

应用启动后，浏览器自动打开 http://localhost:8501

### 功能页面

#### 主页（路径分析）

1. **侧边栏配置**
   - 路径定义来源：上传 YAML 文件或选择预设路径
   - 执行数据来源：上传 CSV 或使用演示数据
   - 演示数据类型：正常/超时偏差/跳步偏差/互斥违反
   - 求解器时间限制：1-30 秒

2. **分析结果展示**
   - 概览指标卡片：综合得分、偏差数量、严重偏差数、路径可行性
   - 甘特图标签页：显示各步骤计划时间窗与实际执行
   - 雷达图标签页：时限遵守/步骤完整/互斥规避/顺序正确
   - 偏差明细面板：按严重程度排序的违反约束列表
   - 分析摘要：快速摘要文本和完整归因报告

#### 患者详情页

点击患者可进入详情页，查看：
- 患者信息和约束满足度评分
- 甘特图（高亮偏差节点）
- 违反约束详情列表
- 整改建议汇总
- 步骤执行明细表格

#### 批量对比页

- 患者得分分布直方图
- 偏差类型分布柱状图/饼图
- 患者明细表格（支持筛选和排序）
- 低分患者（<70分）高亮显示
- 导出功能：CSV 和汇总报告

## 路径定义格式

### YAML 格式（推荐）

```yaml
pathway:
  id: appendectomy           # 路径唯一标识
  name: 急性阑尾炎临床路径   # 路径名称
  version: "2024"            # 版本号

steps:
  - id: step1
    name: 入院评估
    duration_min: 30          # 步骤持续时间（分钟）
    max_start_offset: 0       # 距路径开始的最大开始偏移（分钟）
    requires: []              # 前置步骤列表（必须完成才能开始）
    mutex_with: []            # 互斥步骤列表（不能同时执行）

  - id: step2
    name: 术前检查
    duration_min: 60
    max_start_offset: 120
    requires: [step1]         # 依赖 step1
    mutex_with: [step5]       # 与 step5 互斥

constraints:
  # 时序约束：step_a 完成后，step_b 需在 [min_gap, max_gap] 分钟内开始
  - type: temporal
    step_a: step1
    step_b: step2
    min_gap: 0
    max_gap: 120

  # 互斥约束：两个步骤不能同时执行
  - type: mutex
    steps: [step2, step5]

  # 顺序约束：step_a 必须在 step_b 之前完成
  - type: sequential
    step_a: step1
    step_b: step2
```

### JSON 格式

```json
{
  "pathway": {
    "id": "appendectomy",
    "name": "急性阑尾炎临床路径",
    "version": "2024"
  },
  "steps": [
    {
      "id": "step1",
      "name": "入院评估",
      "duration_min": 30,
      "max_start_offset": 0,
      "requires": [],
      "mutex_with": []
    }
  ],
  "constraints": [
    {
      "type": "temporal",
      "step_a": "step1",
      "step_b": "step2",
      "min_gap": 0,
      "max_gap": 120
    },
    {
      "type": "mutex",
      "steps": ["step2", "step5"]
    }
  ]
}
```

### 约束类型说明

| 类型 | 说明 | 字段 |
|------|------|------|
| temporal | 时序约束：步骤间的时间窗口要求 | step_a, step_b, min_gap, max_gap |
| mutex | 互斥约束：两个步骤不能同时执行 | steps（数组，两个步骤ID） |
| sequential | 顺序约束：step_a 必须在 step_b 之前完成 | step_a, step_b |

## 执行记录格式

### CSV 格式要求

```csv
patient_id,pathway_id,step_id,step_name,planned_start,planned_end,actual_start,actual_end,completed,skipped
P2001,appendectomy,step1,入院评估,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:32:00,true,false
P2001,appendectomy,step2,术前检查,2024-01-01 08:30:00,2024-01-01 09:30:00,2024-01-01 08:35:00,2024-01-01 09:40:00,true,false
```

**字段说明**：

| 字段 | 必填 | 说明 |
|------|------|------|
| patient_id | 是 | 患者唯一标识 |
| pathway_id | 是 | 路径 ID（需与路径定义中的 id 对应） |
| step_id | 是 | 步骤 ID（需与路径定义中的 id 对应） |
| step_name | 否 | 步骤名称 |
| planned_start | 否 | 计划开始时间 |
| planned_end | 否 | 计划结束时间 |
| actual_start | 是 | 实际开始时间 |
| actual_end | 是 | 实际结束时间 |
| completed | 是 | 是否完成（true/false） |
| skipped | 是 | 是否跳过（true/false） |

### 自定义列名映射

如果 CSV 使用不同的列名，可以使用字段映射功能：

```python
from src.adapters.csv_adapter import load_executions_with_mapping

mapping = {
    "patient_no": "patient_id",
    "cp_code": "pathway_id",
    "item_code": "step_id",
    "item_name": "step_name",
    "plan_start": "planned_start",
    "plan_end": "planned_end",
    "real_start": "actual_start",
    "real_end": "actual_end",
    "is_done": "completed",
    "is_skip": "skipped"
}

executions = load_executions_with_mapping("data/custom_format.csv", mapping)
```

## 输出说明

### 满足度评分

| 分数 | 等级 | 含义 |
|------|------|------|
| 90-100 | 优秀 | 完全符合路径规范，无偏差或仅有微小偏差 |
| 70-89 | 良好 | 基本符合路径规范，存在轻微偏差但不影响整体 |
| 50-69 | 一般 | 存在需关注的偏差，需要整改 |
| <50 | 较差 | 严重违反路径约束，需要重点整改 |

### 偏差类型

| 类型 | 严重程度 | 说明 |
|------|----------|------|
| mutex | 高（扣4分/次） | 互斥步骤同时执行 |
| temporal | 中（扣3分/次） | 步骤间时间超出允许范围 |
| sequential | 低（扣2分/次） | 违反步骤先后顺序 |
| skip | 低（扣2分/次） | 跳过了必需的前置步骤 |
| incomplete | 低（扣1分/次） | 步骤未完成 |

### 归因报告示例

```text
【偏差归因报告】患者 P2038

综合得分：0.0 分（较差）

违反约束（3项）：
1. [严重] 互斥违反 - 手术（S05）与入院检查（S01）时间段重叠
   入院检查实际执行时段：2024-01-01 09:00 ~ 2024-01-01 10:00
   手术实际执行时段：2024-01-01 09:30 ~ 2024-01-01 11:00
   建议：手术应在入院检查完成后再开始，或调整检查安排时间

2. [严重] 互斥违反 - 手术（S05）与术前谈话（S03）时间段重叠
   建议：确保互斥步骤不同时执行

3. [严重] 互斥违反 - 手术（S05）与知情同意（S02）时间段重叠
   建议：知情同意应在手术前完成

整改建议：
- 建议调整手术时间安排，确保与互斥步骤无时间冲突
- 建议加强术前流程时间管理，避免步骤重叠
```

## 数据适配器

### CSV 适配器

```python
from src.adapters.csv_adapter import load_executions_from_csv, load_executions_with_mapping

# 使用默认列名加载
executions = load_executions_from_csv("data/executions_normal.csv")

# 使用自定义列名映射加载
executions = load_executions_with_mapping("data/custom.csv", column_mapping)
```

### SQLite 适配器

```python
from src.adapters.db_adapter import connect_db, load_pathway_definitions, load_executions, create_schema

# 连接数据库
with connect_db("data/pathway.db") as db:
    # 创建表结构
    create_schema(db)

    # 加载路径定义
    pathways = load_pathway_definitions(db, pathway_id="appendectomy")

    # 加载执行记录
    executions = load_executions(db, pathway_id="appendectomy", patient_id="P2001")
```

## 测试

### 运行单元测试

```bash
# 运行所有测试
pytest tests/ -v

# 运行测试并生成覆盖率报告
pytest tests/ --cov=src --cov-report=html

# 运行特定测试文件
pytest tests/test_solver.py -v
```

### 运行集成测试

```bash
# CLI 集成测试
python -m src.cli batch --pathway data/pathway_appendectomy.yaml --data data/executions_normal.csv --output output/

# 边界场景测试
python test_edge_cases.py
```

## 常见问题

### Q: 安装 ortools 失败？

A: ortools 可能需要编译依赖。在 Windows 上建议使用预编译 wheel：

```bash
pip install ortools --only-binary=:all:
```

### Q: 求解器返回 infeasible 是什么意思？

A: 表示当前执行数据在约束条件下无解（逻辑冲突），需要检查是否存在严重的互斥违反或约束配置错误。

### Q: 如何添加新的路径定义？

A:
1. 参考 `data/schema.md` 中的格式说明
2. 创建新的 YAML 文件
3. 在 CLI 或 Streamlit 中加载使用

### Q: 支持哪些数据来源？

A:
- CSV 文件（通过 csv_adapter）
- SQLite 数据库（通过 db_adapter）
- Streamlit 支持上传文件

## 输出格式说明

### 甘特图

- 灰色格子：计划时间窗
- 绿色条：正常执行的步骤
- 红色条：超时/偏差的步骤
- 灰色条：跳过的步骤
- 橙红色箭头：违反的互斥关系
- 蓝色箭头：违反的时序约束

### 雷达图维度

| 维度 | 说明 |
|------|------|
| 时限遵守 | 步骤间时间是否在允许范围内 |
| 步骤完整 | 实际完成的步骤比例 |
| 互斥规避 | 是否避免了互斥步骤同时执行 |
| 顺序正确 | 步骤执行顺序是否符合要求 |

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
