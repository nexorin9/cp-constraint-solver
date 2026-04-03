"""CSV 数据读取适配器 - 从 CSV 文件读取患者路径执行记录"""

import csv
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from ..models import PatientExecution, StepExecution


class CsvAdapterError(Exception):
    """CSV 适配器错误"""
    pass


# 默认字段映射
DEFAULT_FIELD_MAPPING = {
    'patient_id': 'patient_id',
    'pathway_id': 'pathway_id',
    'pathway_version': 'pathway_version',
    'step_id': 'step_id',
    'planned_start': 'planned_start',
    'planned_end': 'planned_end',
    'actual_start': 'actual_start',
    'actual_end': 'actual_end',
    'completed': 'completed',
    'skipped': 'skipped',
}


def load_executions_from_csv(
    file_path: Union[str, Path],
    datetime_format: str = '%Y-%m-%d %H:%M:%S',
) -> list[PatientExecution]:
    """从 CSV 文件读取患者路径执行记录

    CSV 格式（默认）：
        patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
        P1000,appendectomy,1.0,step1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
        ...

    Args:
        file_path: CSV 文件路径
        datetime_format: 日期时间格式，默认 '%Y-%m-%d %H:%M:%S'

    Returns:
        PatientExecution 对象列表

    Raises:
        CsvAdapterError: 读取失败或格式错误
    """
    path = Path(file_path)
    if not path.exists():
        raise CsvAdapterError(f"CSV 文件不存在: {file_path}")

    try:
        with open(path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
    except Exception as e:
        raise CsvAdapterError(f"读取 CSV 文件失败: {e}")

    if not rows:
        raise CsvAdapterError("CSV 文件为空")

    # 检查必需字段
    required_fields = ['patient_id', 'pathway_id', 'step_id']
    missing_fields = [f for f in required_fields if f not in rows[0]]
    if missing_fields:
        raise CsvAdapterError(f"CSV 缺少必需字段: {missing_fields}")

    # 按患者分组
    patient_records: dict[str, dict] = {}
    for row in rows:
        patient_id = row.get('patient_id', '').strip()
        if not patient_id:
            continue

        if patient_id not in patient_records:
            patient_records[patient_id] = {
                'patient_id': patient_id,
                'pathway_id': row.get('pathway_id', '').strip() or 'unknown',
                'pathway_version': row.get('pathway_version', '1.0').strip() or '1.0',
                'step_executions': [],
            }

        # 解析步骤执行记录
        step_execution = _parse_step_execution(row, datetime_format)
        if step_execution:
            patient_records[patient_id]['step_executions'].append(step_execution)

    # 转换为 PatientExecution 对象
    executions = []
    for patient_id, data in patient_records.items():
        # 设置路径开始/结束时间
        step_executions = data['step_executions']
        start_time = None
        end_time = None
        if step_executions:
            actual_starts = [se.actual_start for se in step_executions if se.actual_start]
            actual_ends = [se.actual_end for se in step_executions if se.actual_end]
            if actual_starts:
                start_time = min(actual_starts)
            if actual_ends:
                end_time = max(actual_ends)

        execution = PatientExecution(
            patient_id=data['patient_id'],
            pathway_id=data['pathway_id'],
            pathway_version=data['pathway_version'],
            step_executions=step_executions,
            start_time=start_time,
            end_time=end_time,
        )
        executions.append(execution)

    # 按患者ID排序
    executions.sort(key=lambda x: x.patient_id)
    return executions


def load_executions_with_mapping(
    file_path: Union[str, Path],
    field_mapping: dict[str, str],
    datetime_format: str = '%Y-%m-%d %H:%M:%S',
) -> list[PatientExecution]:
    """从 CSV 文件读取患者路径执行记录（支持自定义字段映射）

    当 CSV 文件的列名与默认格式不一致时使用此函数。

    Args:
        file_path: CSV 文件路径
        field_mapping: 字段映射字典，格式为 {目标字段: 源字段名}
            例如: {'patient_id': 'patient_no', 'step_id': 'action_code', ...}
        datetime_format: 日期时间格式，默认 '%Y-%m-%d %H:%M:%S'

    Returns:
        PatientExecution 对象列表

    Raises:
        CsvAdapterError: 读取失败或格式错误

    Example:
        mapping = {
            'patient_id': 'patient_no',
            'pathway_id': 'cp_code',
            'step_id': 'item_code',
            'actual_start': 'start_time',
            'actual_end': 'end_time',
            'completed': 'is_finished',
            'skipped': 'is_skipped',
        }
        executions = load_executions_with_mapping('data.csv', mapping)
    """
    path = Path(file_path)
    if not path.exists():
        raise CsvAdapterError(f"CSV 文件不存在: {file_path}")

    try:
        with open(path, 'r', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            rows = list(reader)
    except Exception as e:
        raise CsvAdapterError(f"读取 CSV 文件失败: {e}")

    if not rows:
        raise CsvAdapterError("CSV 文件为空")

    # 检查必需字段映射
    required_targets = ['patient_id', 'pathway_id', 'step_id']
    missing_targets = [t for t in required_targets if t not in field_mapping]
    if missing_targets:
        raise CsvAdapterError(f"字段映射缺少必需目标字段: {missing_targets}")

    # 按患者分组
    patient_records: dict[str, dict] = {}
    for row in rows:
        # 应用字段映射
        mapped_row = {}
        for target_field, source_field in field_mapping.items():
            mapped_row[target_field] = row.get(source_field, '').strip() if source_field in row else ''

        patient_id = mapped_row.get('patient_id', '').strip()
        if not patient_id:
            continue

        if patient_id not in patient_records:
            patient_records[patient_id] = {
                'patient_id': patient_id,
                'pathway_id': mapped_row.get('pathway_id', '').strip() or 'unknown',
                'pathway_version': mapped_row.get('pathway_version', '').strip() or '1.0',
                'step_executions': [],
            }

        # 解析步骤执行记录
        step_execution = _parse_step_execution(mapped_row, datetime_format)
        if step_execution:
            patient_records[patient_id]['step_executions'].append(step_execution)

    # 转换为 PatientExecution 对象
    executions = []
    for patient_id, data in patient_records.items():
        # 设置路径开始/结束时间
        step_executions = data['step_executions']
        start_time = None
        end_time = None
        if step_executions:
            actual_starts = [se.actual_start for se in step_executions if se.actual_start]
            actual_ends = [se.actual_end for se in step_executions if se.actual_end]
            if actual_starts:
                start_time = min(actual_starts)
            if actual_ends:
                end_time = max(actual_ends)

        execution = PatientExecution(
            patient_id=data['patient_id'],
            pathway_id=data['pathway_id'],
            pathway_version=data['pathway_version'],
            step_executions=step_executions,
            start_time=start_time,
            end_time=end_time,
        )
        executions.append(execution)

    # 按患者ID排序
    executions.sort(key=lambda x: x.patient_id)
    return executions


def _parse_step_execution(
    row: dict[str, str],
    datetime_format: str,
) -> Optional[StepExecution]:
    """解析一行 CSV 数据为 StepExecution 对象

    Args:
        row: CSV 行字典
        datetime_format: 日期时间格式

    Returns:
        StepExecution 对象，若 step_id 为空则返回 None
    """
    step_id = row.get('step_id', '').strip()
    if not step_id:
        return None

    # 解析日期时间字段
    planned_start = _parse_datetime(row.get('planned_start', ''), datetime_format)
    planned_end = _parse_datetime(row.get('planned_end', ''), datetime_format)
    actual_start = _parse_datetime(row.get('actual_start', ''), datetime_format)
    actual_end = _parse_datetime(row.get('actual_end', ''), datetime_format)

    # 解析布尔字段
    completed = _parse_bool(row.get('completed', 'False'))
    skipped = _parse_bool(row.get('skipped', 'False'))

    return StepExecution(
        step_id=step_id,
        planned_start=planned_start,
        planned_end=planned_end,
        actual_start=actual_start,
        actual_end=actual_end,
        completed=completed,
        skipped=skipped,
    )


def _parse_datetime(value: str, datetime_format: str) -> Optional[datetime]:
    """解析日期时间字符串"""
    if not value:
        return None
    try:
        return datetime.strptime(value, datetime_format)
    except ValueError:
        # 尝试其他常见格式
        for fmt in ['%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M:%S', '%Y-%m-%d', '%Y/%m/%d']:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None


def _parse_bool(value: str) -> bool:
    """解析布尔值"""
    if isinstance(value, bool):
        return value
    if not value:
        return False
    return value.strip().lower() in ('true', '1', 'yes', '是', 't', 'y')
