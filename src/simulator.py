"""临床路径模拟数据生成器 - 生成服从路径约束的正常数据和注入偏差的异常数据"""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional, Union

from .models import (
    PathDefinition,
    PathStep,
    PatientExecution,
    StepExecution,
)


class SimulatorError(Exception):
    """模拟器错误"""
    pass


def generate_normal_execution(
    pathway: PathDefinition,
    patient_id: str,
    base_time: Optional[datetime] = None,
    time_jitter_min: int = 5,
) -> PatientExecution:
    """生成符合路径约束的正常执行数据

    Args:
        pathway: 路径定义
        patient_id: 患者ID
        base_time: 基准时间（路径开始时间），默认为当前时间
        time_jitter_min: 时间抖动范围（分钟），模拟轻微的时间波动

    Returns:
        PatientExecution 对象
    """
    if base_time is None:
        base_time = datetime.now()

    # 按拓扑顺序排列步骤
    step_order = _topological_sort(pathway)
    step_executions = []
    current_time = base_time

    for step in step_order:
        # 计划时间
        planned_start = current_time + timedelta(minutes=random.randint(-time_jitter_min, time_jitter_min))
        planned_end = planned_start + timedelta(minutes=step.duration_min)

        # 实际时间（轻微波动）
        actual_start = planned_start + timedelta(minutes=random.randint(-time_jitter_min, time_jitter_min))
        actual_end = actual_start + timedelta(minutes=step.duration_min)

        se = StepExecution(
            step_id=step.id,
            planned_start=planned_start,
            planned_end=planned_end,
            actual_start=actual_start,
            actual_end=actual_end,
            completed=True,
            skipped=False,
        )
        step_executions.append(se)
        current_time = actual_end

    return PatientExecution(
        patient_id=patient_id,
        pathway_id=pathway.id,
        pathway_version=pathway.version,
        step_executions=step_executions,
        start_time=base_time,
        end_time=current_time,
    )


def inject_timeout_deviation(
    execution: PatientExecution,
    pathway: PathDefinition,
    deviation_min: int = 120,
) -> PatientExecution:
    """注入超时偏差 - 某个步骤实际开始时间晚于计划开始时间

    Args:
        execution: 原始执行记录
        pathway: 路径定义
        deviation_min: 超时分钟数

    Returns:
        修改后的 PatientExecution
    """
    # 随机选择一个非初始步骤注入超时
    eligible_steps = [se for se in execution.step_executions if se.actual_start and se.step_id != pathway.steps[0].id]
    if not eligible_steps:
        return execution

    target = random.choice(eligible_steps)
    for se in execution.step_executions:
        if se.step_id == target.step_id:
            # 延迟开始
            se.actual_start = se.actual_start + timedelta(minutes=deviation_min)
            se.actual_end = se.actual_end + timedelta(minutes=deviation_min)
            # 更新后续步骤
            break

    # 更新后续步骤的时间
    _propagate_time_changes(execution, pathway)
    return execution


def inject_skip_deviation(
    execution: PatientExecution,
) -> PatientExecution:
    """注入跳步偏差 - 跳过某个非关键步骤

    Args:
        execution: 原始执行记录

    Returns:
        修改后的 PatientExecution
    """
    # 随机选择一个步骤跳过（跳过率约30%概率选中的步骤）
    # 排除第一个和最后一个步骤
    eligible_steps = [se for se in execution.step_executions[1:-1] if not se.skipped]
    if not eligible_steps:
        return execution

    target = random.choice(eligible_steps)
    for se in execution.step_executions:
        if se.step_id == target.step_id:
            se.skipped = True
            se.completed = False
            se.actual_start = None
            se.actual_end = None
            break

    return execution


def inject_mutex_violation(
    execution: PatientExecution,
    pathway: PathDefinition,
) -> PatientExecution:
    """注入互斥违反偏差 - 同时执行两个互斥步骤

    Args:
        execution: 原始执行记录
        pathway: 路径定义

    Returns:
        修改后的 PatientExecution
    """
    # 查找存在互斥关系的步骤对
    mutex_pairs = []
    for step in pathway.steps:
        for mutex_id in step.mutex_with:
            step_def = pathway.get_step(step.id)
            mutex_step = pathway.get_step(mutex_id)
            if step_def and mutex_step:
                mutex_pairs.append((step.id, mutex_id))

    if not mutex_pairs:
        return execution

    # 随机选择一个互斥对
    mutex_pair = random.choice(mutex_pairs)
    step_a_id, step_b_id = mutex_pair

    # 找到对应的执行记录
    se_a = None
    se_b = None
    for se in execution.step_executions:
        if se.step_id == step_a_id:
            se_a = se
        if se.step_id == step_b_id:
            se_b = se

    if se_a and se_b and se_a.completed and se_b.completed:
        # 调整时间使两者重叠（互斥违反）
        # 让 step_b 在 step_a 执行期间开始
        overlap_min = min(se_a.actual_end - se_a.actual_start, timedelta(minutes=30)).total_seconds() / 60
        se_b.actual_start = se_a.actual_start - timedelta(minutes=10)  # 提前10分钟开始
        planned_duration = (se_b.planned_end - se_b.planned_start).total_seconds() / 60
        se_b.actual_end = se_b.actual_start + timedelta(minutes=planned_duration)

    return execution


def generate_batch(
    pathway: PathDefinition,
    count: int,
    normal_ratio: float = 0.7,
    timeout_ratio: float = 0.1,
    skip_ratio: float = 0.13,
    mutex_ratio: float = 0.1,
    base_time: Optional[datetime] = None,
) -> list[PatientExecution]:
    """批量生成执行数据

    Args:
        pathway: 路径定义
        count: 生成数量
        normal_ratio: 正常数据比例
        timeout_ratio: 超时偏差比例
        skip_ratio: 跳步偏差比例
        mutex_ratio: 互斥违反比例
        base_time: 基准时间

    Returns:
        PatientExecution 列表
    """
    if abs(normal_ratio + timeout_ratio + skip_ratio + mutex_ratio - 1.0) > 0.001:
        raise SimulatorError(f"比例之和必须为1.0，当前: {normal_ratio + timeout_ratio + skip_ratio + mutex_ratio}")

    executions = []
    normal_count = int(count * normal_ratio)
    timeout_count = int(count * timeout_ratio)
    skip_count = int(count * skip_ratio)
    mutex_count = int(count * mutex_ratio)

    # 生成正常数据
    for i in range(normal_count):
        if base_time:
            t = base_time + timedelta(hours=i)
        else:
            t = datetime.now() + timedelta(hours=i)
        exec_data = generate_normal_execution(pathway, f"P{1000+i:04d}", t)
        executions.append(exec_data)

    # 生成超时偏差数据
    for i in range(timeout_count):
        if base_time:
            t = base_time + timedelta(hours=normal_count + i)
        else:
            t = datetime.now() + timedelta(hours=normal_count + i)
        exec_data = generate_normal_execution(pathway, f"P{1000+normal_count+i:04d}", t)
        exec_data = inject_timeout_deviation(exec_data, pathway, deviation_min=random.randint(60, 180))
        executions.append(exec_data)

    # 生成跳步偏差数据
    for i in range(skip_count):
        if base_time:
            t = base_time + timedelta(hours=normal_count + timeout_count + i)
        else:
            t = datetime.now() + timedelta(hours=normal_count + timeout_count + i)
        exec_data = generate_normal_execution(pathway, f"P{1000+normal_count+timeout_count+i:04d}", t)
        exec_data = inject_skip_deviation(exec_data)
        executions.append(exec_data)

    # 生成互斥违反偏差数据
    for i in range(mutex_count):
        if base_time:
            t = base_time + timedelta(hours=normal_count + timeout_count + skip_count + i)
        else:
            t = datetime.now() + timedelta(hours=normal_count + timeout_count + skip_count + i)
        exec_data = generate_normal_execution(pathway, f"P{1000+normal_count+timeout_count+skip_count+i:04d}", t)
        exec_data = inject_mutex_violation(exec_data, pathway)
        executions.append(exec_data)

    # 打乱顺序
    random.shuffle(executions)
    return executions


def export_to_csv(executions: list[PatientExecution], output_path: Union[str, Path]) -> None:
    """导出执行数据到 CSV 文件

    Args:
        executions: 执行数据列表
        output_path: 输出文件路径

    Raises:
        SimulatorError: 导出失败
    """
    path = Path(output_path)
    try:
        with open(path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            # 写入表头
            writer.writerow([
                'patient_id', 'pathway_id', 'pathway_version',
                'step_id', 'planned_start', 'planned_end',
                'actual_start', 'actual_end', 'completed', 'skipped'
            ])

            # 写入数据
            for exec_data in executions:
                for se in exec_data.step_executions:
                    writer.writerow([
                        exec_data.patient_id,
                        exec_data.pathway_id,
                        exec_data.pathway_version,
                        se.step_id,
                        _format_datetime(se.planned_start),
                        _format_datetime(se.planned_end),
                        _format_datetime(se.actual_start),
                        _format_datetime(se.actual_end),
                        se.completed,
                        se.skipped,
                    ])
    except Exception as e:
        raise SimulatorError(f"导出 CSV 失败: {e}")


def _topological_sort(pathway: PathDefinition) -> list[PathStep]:
    """拓扑排序，确保前置步骤在后续步骤之前"""
    steps = pathway.steps
    in_degree = {step.id: 0 for step in steps}
    adjacency = {step.id: [] for step in steps}

    # 构建依赖图
    for step in steps:
        for req_id in step.requires:
            adjacency[req_id].append(step.id)
            in_degree[step.id] += 1

    # Kahn's algorithm
    queue = [step_id for step_id, degree in in_degree.items() if degree == 0]
    result = []

    while queue:
        current = queue.pop(0)
        step = pathway.get_step(current)
        if step:
            result.append(step)
        for neighbor in adjacency[current]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)

    return result


def _propagate_time_changes(execution: PatientExecution, pathway: PathDefinition) -> None:
    """传播时间变化到后续步骤"""
    step_exec_map = {se.step_id: se for se in execution.step_executions}
    order = _topological_sort(pathway)

    last_end = None
    for step in order:
        se = step_exec_map.get(step.id)
        if se and se.actual_start:
            if last_end and se.actual_start < last_end:
                se.actual_start = last_end
                se.actual_end = se.actual_start + timedelta(minutes=step.duration_min)
            last_end = se.actual_end


def _format_datetime(dt: Optional[datetime]) -> str:
    """格式化日期时间"""
    if dt is None:
        return ''
    return dt.strftime('%Y-%m-%d %H:%M:%S')
