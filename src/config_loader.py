"""临床路径配置加载器 - 支持 YAML 和 JSON 格式"""

import json
from pathlib import Path
from typing import Optional, Union

import yaml

from .models import (
    PathConstraint,
    PathDefinition,
    PathStep,
    PatientExecution,
    StepExecution,
)


class ConfigLoaderError(Exception):
    """配置加载错误"""
    pass


def load_yaml(file_path: Union[str, Path]) -> dict:
    """从 YAML 文件加载配置

    Args:
        file_path: YAML 文件路径

    Returns:
        解析后的字典

    Raises:
        ConfigLoaderError: 文件不存在或解析失败
    """
    path = Path(file_path)
    if not path.exists():
        raise ConfigLoaderError(f"文件不存在: {file_path}")

    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = yaml.safe_load(f)
        return data or {}
    except yaml.YAMLError as e:
        raise ConfigLoaderError(f"YAML 解析失败: {e}")
    except Exception as e:
        raise ConfigLoaderError(f"读取文件失败: {e}")


def load_json(file_path: Union[str, Path]) -> dict:
    """从 JSON 文件加载配置

    Args:
        file_path: JSON 文件路径

    Returns:
        解析后的字典

    Raises:
        ConfigLoaderError: 文件不存在或解析失败
    """
    path = Path(file_path)
    if not path.exists():
        raise ConfigLoaderError(f"文件不存在: {file_path}")

    try:
        with open(path, 'r', encoding='utf-8') as f:
            data = json.load(f)
        return data
    except json.JSONDecodeError as e:
        raise ConfigLoaderError(f"JSON 解析失败: {e}")
    except Exception as e:
        raise ConfigLoaderError(f"读取文件失败: {e}")


def _parse_path_step(step_data: dict) -> PathStep:
    """解析步骤数据为 PathStep 对象

    Args:
        step_data: 步骤数据字典

    Returns:
        PathStep 对象

    Raises:
        ConfigLoaderError: 步骤数据格式错误
    """
    required_fields = ['id', 'name', 'duration_min']
    for field in required_fields:
        if field not in step_data:
            raise ConfigLoaderError(f"步骤缺少必需字段: {field}")

    return PathStep(
        id=step_data['id'],
        name=step_data['name'],
        duration_min=step_data['duration_min'],
        max_start_offset=step_data.get('max_start_offset'),
        requires=step_data.get('requires', []),
        mutex_with=step_data.get('mutex_with', []),
    )


def _parse_path_constraint(constraint_data: dict) -> PathConstraint:
    """解析约束数据为 PathConstraint 对象

    Args:
        constraint_data: 约束数据字典

    Returns:
        PathConstraint 对象

    Raises:
        ConfigLoaderError: 约束数据格式错误
    """
    required_fields = ['type', 'source_step_id']
    for field in required_fields:
        if field not in constraint_data:
            raise ConfigLoaderError(f"约束缺少必需字段: {field}")

    return PathConstraint(
        type=constraint_data['type'],
        source_step_id=constraint_data['source_step_id'],
        target_step_id=constraint_data.get('target_step_id'),
        min_gap=constraint_data.get('min_gap'),
        max_gap=constraint_data.get('max_gap'),
        description=constraint_data.get('description'),
    )


def load_path_definition(
    file_path: Union[str, Path],
    format: Optional[str] = None,
) -> PathDefinition:
    """加载路径定义文件

    Args:
        file_path: 路径定义文件路径
        format: 文件格式 ('yaml' 或 'json')，如果为 None 则根据扩展名自动判断

    Returns:
        PathDefinition 对象

    Raises:
        ConfigLoaderError: 文件不存在、格式错误或验证失败
    """
    path = Path(file_path)

    # 自动判断格式
    if format is None:
        suffix = path.suffix.lower()
        if suffix in ['.yaml', '.yml']:
            format = 'yaml'
        elif suffix == '.json':
            format = 'json'
        else:
            raise ConfigLoaderError(f"无法根据扩展名判断格式: {suffix}")

    # 加载数据
    if format == 'yaml':
        data = load_yaml(path)
    elif format == 'json':
        data = load_json(path)
    else:
        raise ConfigLoaderError(f"不支持的格式: {format}")

    # 验证必需字段
    required_fields = ['id', 'name', 'steps']
    for field in required_fields:
        if field not in data:
            raise ConfigLoaderError(f"路径定义缺少必需字段: {field}")

    # 解析步骤
    steps = []
    for i, step_data in enumerate(data.get('steps', [])):
        try:
            step = _parse_path_step(step_data)
            steps.append(step)
        except Exception as e:
            raise ConfigLoaderError(f"解析步骤 {i} 失败: {e}")

    # 解析约束
    constraints = []
    for i, constraint_data in enumerate(data.get('constraints', [])):
        try:
            constraint = _parse_path_constraint(constraint_data)
            constraints.append(constraint)
        except Exception as e:
            raise ConfigLoaderError(f"解析约束 {i} 失败: {e}")

    # 构建 PathDefinition
    pathway = PathDefinition(
        id=data['id'],
        name=data['name'],
        version=str(data.get('version', '1.0')),
        steps=steps,
        constraints=constraints,
        description=data.get('description'),
    )

    # 验证引用
    ref_errors = pathway.validate_references()
    if ref_errors:
        raise ConfigLoaderError(f"路径定义引用错误:\n" + "\n".join(f"  - {err}" for err in ref_errors))

    # 检测循环依赖
    cycle_errors = pathway.check_circular_dependencies()
    if cycle_errors:
        raise ConfigLoaderError(f"路径定义存在循环依赖:\n" + "\n".join(f"  - {err}" for err in cycle_errors))

    return pathway


def load_path_definition_from_dict(data: dict) -> PathDefinition:
    """从字典加载路径定义

    Args:
        data: 路径定义字典

    Returns:
        PathDefinition 对象

    Raises:
        ConfigLoaderError: 数据格式错误或验证失败
    """
    # 验证必需字段
    required_fields = ['id', 'name', 'steps']
    for field in required_fields:
        if field not in data:
            raise ConfigLoaderError(f"路径定义缺少必需字段: {field}")

    # 解析步骤
    steps = []
    for i, step_data in enumerate(data.get('steps', [])):
        try:
            step = _parse_path_step(step_data)
            steps.append(step)
        except Exception as e:
            raise ConfigLoaderError(f"解析步骤 {i} 失败: {e}")

    # 解析约束
    constraints = []
    for i, constraint_data in enumerate(data.get('constraints', [])):
        try:
            constraint = _parse_path_constraint(constraint_data)
            constraints.append(constraint)
        except Exception as e:
            raise ConfigLoaderError(f"解析约束 {i} 失败: {e}")

    # 构建 PathDefinition
    pathway = PathDefinition(
        id=data['id'],
        name=data['name'],
        version=str(data.get('version', '1.0')),
        steps=steps,
        constraints=constraints,
        description=data.get('description'),
    )

    # 验证引用
    ref_errors = pathway.validate_references()
    if ref_errors:
        raise ConfigLoaderError(f"路径定义引用错误:\n" + "\n".join(f"  - {err}" for err in ref_errors))

    # 检测循环依赖
    cycle_errors = pathway.check_circular_dependencies()
    if cycle_errors:
        raise ConfigLoaderError(f"路径定义存在循环依赖:\n" + "\n".join(f"  - {err}" for err in cycle_errors))

    return pathway


def _parse_step_execution(exec_data: dict) -> StepExecution:
    """解析步骤执行数据

    Args:
        exec_data: 步骤执行数据字典

    Returns:
        StepExecution 对象
    """
    from datetime import datetime

    def parse_datetime(value: Union[str, datetime, None]) -> Optional[datetime]:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            # 支持多种日期格式
            formats = [
                '%Y-%m-%d %H:%M:%S',
                '%Y-%m-%d %H:%M',
                '%Y-%m-%d',
                '%Y/%m/%d %H:%M:%S',
                '%Y/%m/%d %H:%M',
                '%Y/%m/%d',
            ]
            for fmt in formats:
                try:
                    return datetime.strptime(value, fmt)
                except ValueError:
                    continue
            raise ConfigLoaderError(f"无法解析日期时间: {value}")
        return value

    return StepExecution(
        step_id=exec_data['step_id'],
        planned_start=parse_datetime(exec_data.get('planned_start')),
        planned_end=parse_datetime(exec_data.get('planned_end')),
        actual_start=parse_datetime(exec_data.get('actual_start')),
        actual_end=parse_datetime(exec_data.get('actual_end')),
        completed=exec_data.get('completed', False),
        skipped=exec_data.get('skipped', False),
    )


def load_patient_execution(file_path: Union[str, Path]) -> list[PatientExecution]:
    """加载患者执行记录

    Args:
        file_path: 患者执行记录文件路径（CSV 或 JSON）

    Returns:
        PatientExecution 对象列表

    Raises:
        ConfigLoaderError: 文件不存在或解析失败
    """
    path = Path(file_path)

    if path.suffix.lower() == '.json':
        return _load_patient_execution_json(path)
    elif path.suffix.lower() == '.csv':
        return _load_patient_execution_csv(path)
    else:
        raise ConfigLoaderError(f"不支持的执行记录文件格式: {path.suffix}")


def _load_patient_execution_json(path: Path) -> list[PatientExecution]:
    """从 JSON 文件加载患者执行记录"""
    data = load_json(path)

    if not isinstance(data, dict):
        raise ConfigLoaderError("JSON 根对象必须是字典")

    patients = []
    executions = data.get('executions', [data])  # 支持单条或多条记录

    for i, exec_data in enumerate(executions):
        try:
            step_executions = [
                _parse_step_execution(se) for se in exec_data.get('step_executions', [])
            ]
            patient = PatientExecution(
                patient_id=exec_data['patient_id'],
                pathway_id=exec_data['pathway_id'],
                pathway_version=exec_data.get('pathway_version', '1.0'),
                step_executions=step_executions,
                start_time=exec_data.get('start_time'),
                end_time=exec_data.get('end_time'),
            )
            patients.append(patient)
        except Exception as e:
            raise ConfigLoaderError(f"解析执行记录 {i} 失败: {e}")

    return patients


def _load_patient_execution_csv(path: Path) -> list[PatientExecution]:
    """从 CSV 文件加载患者执行记录"""
    try:
        import pandas as pd
    except ImportError:
        raise ConfigLoaderError("加载 CSV 文件需要安装 pandas: pip install pandas")

    try:
        df = pd.read_csv(path)
    except Exception as e:
        raise ConfigLoaderError(f"读取 CSV 文件失败: {e}")

    # 按 patient_id 分组
    if 'patient_id' not in df.columns:
        raise ConfigLoaderError("CSV 必须包含 patient_id 列")

    patients = []
    for patient_id, group in df.groupby('patient_id'):
        step_executions = []
        for _, row in group.iterrows():
            from datetime import datetime

            def parse_val(v):
                if pd.isna(v) or v == '':
                    return None
                if isinstance(v, str):
                    for fmt in ['%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%Y-%m-%d', '%Y/%m/%d %H:%M:%S', '%Y/%m/%d']:
                        try:
                            return datetime.strptime(v, fmt)
                        except ValueError:
                            continue
                return v

            se = StepExecution(
                step_id=str(row.get('step_id', '')),
                planned_start=parse_val(row.get('planned_start')),
                planned_end=parse_val(row.get('planned_end')),
                actual_start=parse_val(row.get('actual_start')),
                actual_end=parse_val(row.get('actual_end')),
                completed=bool(row.get('completed', False)),
                skipped=bool(row.get('skipped', False)),
            )
            step_executions.append(se)

        patient = PatientExecution(
            patient_id=str(patient_id),
            pathway_id=str(group.iloc[0].get('pathway_id', 'unknown')),
            pathway_version=str(group.iloc[0].get('pathway_version', '1.0')),
            step_executions=step_executions,
        )
        patients.append(patient)

    return patients
