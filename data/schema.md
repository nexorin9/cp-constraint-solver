# 临床路径定义格式说明

## 概述

临床路径定义文件用于描述医疗过程的步骤、约束和时间要求。本系统支持 YAML 和 JSON 两种格式。

## 文件结构

### 顶层字段

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| id | string | 是 | 路径唯一标识符 |
| name | string | 是 | 路径名称 |
| version | string | 否 | 版本号，默认 "1.0" |
| description | string | 否 | 路径描述 |
| steps | array | 是 | 路径步骤列表 |
| constraints | array | 否 | 路径约束列表 |

## 步骤定义 (steps)

每个步骤包含以下字段：

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| id | string | 是 | 步骤唯一标识符 |
| name | string | 是 | 步骤名称 |
| duration_min | integer | 是 | 步骤持续时间（分钟） |
| max_start_offset | integer | 否 | 最晚开始时间偏移（分钟），从路径开始计算 |
| requires | array | 否 | 前置步骤ID列表，表示顺序依赖关系 |
| mutex_with | array | 否 | 互斥步骤ID列表，表示不能同时执行的步骤 |

### requires（前置依赖）

定义该步骤必须在哪些步骤完成后才能开始。

```yaml
- id: S03
  name: 手术
  requires:
    - S02  # 术前检查完成后才能手术
```

### mutex_with（互斥关系）

定义该步骤不能与哪些步骤同时执行。

```yaml
- id: S05
  name: 手术
  mutex_with:
    - S01  # 手术期间不能进行入院评估
```

## 约束定义 (constraints)

约束用于定义步骤之间的时间和其他逻辑关系。

### 约束类型

| 类型 | 说明 |
|------|------|
| temporal | 时间约束，定义步骤间的最小/最大时间间隔 |
| mutex | 互斥约束，定义不能同时执行的步骤 |
| sequential | 顺序约束，定义必须先后执行的步骤 |

### temporal（时间约束）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 固定值 "temporal" |
| source_step_id | string | 是 | 源步骤ID |
| target_step_id | string | 是 | 目标步骤ID |
| min_gap | integer | 否 | 最小时间间隔（分钟） |
| max_gap | integer | 否 | 最大时间间隔（分钟） |
| description | string | 否 | 约束描述 |

```yaml
constraints:
  - type: temporal
    source_step_id: S01
    target_step_id: S02
    min_gap: 30
    description: 术前检查应在入院评估完成后30分钟开始
```

### mutex（互斥约束）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 固定值 "mutex" |
| source_step_id | string | 是 | 源步骤ID |
| target_step_id | string | 是 | 目标步骤ID |
| description | string | 否 | 约束描述 |

```yaml
constraints:
  - type: mutex
    source_step_id: S05
    target_step_id: S01
    description: 手术期间不可进行入院评估
```

### sequential（顺序约束）

| 字段 | 类型 | 必填 | 说明 |
|------|------|------|------|
| type | string | 是 | 固定值 "sequential" |
| source_step_id | string | 是 | 源步骤ID |
| target_step_id | string | 是 | 目标步骤ID |
| description | string | 否 | 约束描述 |

```yaml
constraints:
  - type: sequential
    source_step_id: S01
    target_step_id: S02
    description: 入院评估完成后才能开始检查
```

## 完整示例

```yaml
id: appendectomy
name: 急性阑尾炎临床路径
version: "1.0"
description: 急性阑尾炎腹腔镜切除术临床路径

steps:
  - id: S01
    name: 入院评估
    duration_min: 60
    max_start_offset: 0
  - id: S02
    name: 术前检查
    duration_min: 120
    max_start_offset: 180
    requires:
      - S01
  - id: S03
    name: 手术
    duration_min: 90
    max_start_offset: 300
    requires:
      - S02
  - id: S04
    name: 术后恢复
    duration_min: 180
    max_start_offset: 480
    requires:
      - S03

constraints:
  - type: temporal
    source_step_id: S01
    target_step_id: S02
    min_gap: 30
    description: 术前检查应在入院评估完成后30分钟开始
  - type: temporal
    source_step_id: S02
    target_step_id: S03
    min_gap: 60
    description: 手术应在术前检查完成后60分钟开始
  - type: mutex
    source_step_id: S03
    target_step_id: S01
    description: 手术期间不可进行入院评估
```

## 验证规则

系统会自动进行以下验证：

1. **引用检查**：所有 `requires`、`mutex_with` 和约束中引用的步骤ID必须存在于 `steps` 列表中
2. **循环依赖检测**：检测 `requires` 字段中是否存在循环依赖（如 A->B->C->A）
3. **约束类型验证**：约束类型必须是 `temporal`、`mutex` 或 `sequential` 之一

## 使用场景

- **急性阑尾炎路径 (appendectomy)**：10步骤，含入院、术前检查、手术、术后恢复、出院等
- **胆囊切除术路径 (cholecystectomy)**：11步骤，含详细的术前讨论、知情同意、术后恢复等

## JSON 格式

除 YAML 外，系统也支持 JSON 格式的路径定义：

```json
{
  "id": "appendectomy",
  "name": "急性阑尾炎临床路径",
  "version": "1.0",
  "steps": [
    {
      "id": "S01",
      "name": "入院评估",
      "duration_min": 60,
      "max_start_offset": 0
    }
  ],
  "constraints": []
}
```