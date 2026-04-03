"""Pytest fixtures for unit tests"""

from datetime import datetime, timedelta
import pytest
from src.models import (
    PathStep,
    PathConstraint,
    PathDefinition,
    StepExecution,
    PatientExecution,
)


@pytest.fixture
def simple_pathway():
    """创建一个简单的路径定义（无约束）"""
    steps = [
        PathStep(id="S1", name="步骤1", duration_min=30),
        PathStep(id="S2", name="步骤2", duration_min=30),
        PathStep(id="S3", name="步骤3", duration_min=30),
    ]
    return PathDefinition(
        id="test_pathway",
        name="测试路径",
        version="1.0",
        steps=steps,
    )


@pytest.fixture
def pathway_with_mutex():
    """创建带有互斥约束的路径"""
    steps = [
        PathStep(id="S1", name="步骤1", duration_min=30),
        PathStep(id="S2", name="步骤2", duration_min=30),
        PathStep(id="S3", name="步骤3", duration_min=30, mutex_with=["S1"]),
    ]
    constraints = [
        PathConstraint(type="mutex", source_step_id="S1", target_step_id="S3"),
    ]
    return PathDefinition(
        id="mutex_pathway",
        name="互斥路径",
        version="1.0",
        steps=steps,
        constraints=constraints,
    )


@pytest.fixture
def pathway_with_temporal():
    """创建带有时限约束的路径"""
    steps = [
        PathStep(id="S1", name="入院评估", duration_min=30),
        PathStep(id="S2", name="术前检查", duration_min=60),
        PathStep(id="S3", name="手术", duration_min=120),
    ]
    constraints = [
        PathConstraint(
            type="temporal",
            source_step_id="S1",
            target_step_id="S2",
            min_gap=30,
            description="术前检查应在入院评估后30分钟开始",
        ),
        PathConstraint(
            type="temporal",
            source_step_id="S2",
            target_step_id="S3",
            min_gap=30,
            description="手术应在术前检查后30分钟开始",
        ),
    ]
    return PathDefinition(
        id="temporal_pathway",
        name="时限路径",
        version="1.0",
        steps=steps,
        constraints=constraints,
    )


@pytest.fixture
def pathway_with_sequential():
    """创建带有顺序约束的路径"""
    steps = [
        PathStep(id="S1", name="入院", duration_min=30),
        PathStep(id="S2", name="检查", duration_min=60, requires=["S1"]),
        PathStep(id="S3", name="手术", duration_min=120, requires=["S2"]),
    ]
    return PathDefinition(
        id="sequential_pathway",
        name="顺序路径",
        version="1.0",
        steps=steps,
    )


@pytest.fixture
def normal_execution():
    """创建正常的执行记录（符合所有约束）"""
    base_time = datetime(2024, 1, 1, 8, 0, 0)
    step_executions = [
        StepExecution(
            step_id="S1",
            planned_start=base_time,
            planned_end=base_time + timedelta(minutes=30),
            actual_start=base_time + timedelta(minutes=5),
            actual_end=base_time + timedelta(minutes=35),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S2",
            planned_start=base_time + timedelta(minutes=30),
            planned_end=base_time + timedelta(minutes=90),
            actual_start=base_time + timedelta(minutes=40),
            actual_end=base_time + timedelta(minutes=100),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S3",
            planned_start=base_time + timedelta(minutes=90),
            planned_end=base_time + timedelta(minutes=210),
            actual_start=base_time + timedelta(minutes=110),
            actual_end=base_time + timedelta(minutes=230),
            completed=True,
            skipped=False,
        ),
    ]
    return PatientExecution(
        patient_id="P001",
        pathway_id="test_pathway",
        pathway_version="1.0",
        step_executions=step_executions,
        start_time=base_time,
        end_time=base_time + timedelta(minutes=230),
    )


@pytest.fixture
def mutex_violation_execution():
    """创建互斥违反的执行记录（S1和S3同时完成）"""
    base_time = datetime(2024, 1, 1, 8, 0, 0)
    step_executions = [
        StepExecution(
            step_id="S1",
            actual_start=base_time,
            actual_end=base_time + timedelta(minutes=30),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S2",
            actual_start=base_time + timedelta(minutes=30),
            actual_end=base_time + timedelta(minutes=60),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S3",
            actual_start=base_time + timedelta(minutes=10),  # 与S1重叠！
            actual_end=base_time + timedelta(minutes=40),
            completed=True,
            skipped=False,
        ),
    ]
    return PatientExecution(
        patient_id="P002",
        pathway_id="mutex_pathway",
        pathway_version="1.0",
        step_executions=step_executions,
        start_time=base_time,
        end_time=base_time + timedelta(minutes=60),
    )


@pytest.fixture
def skip_violation_execution():
    """创建跳步违反的执行记录"""
    base_time = datetime(2024, 1, 1, 8, 0, 0)
    step_executions = [
        StepExecution(
            step_id="S1",
            actual_start=base_time,
            actual_end=base_time + timedelta(minutes=30),
            completed=True,
            skipped=False,
        ),
        # S2被跳过了
        StepExecution(
            step_id="S3",
            actual_start=base_time + timedelta(minutes=30),
            actual_end=base_time + timedelta(minutes=150),
            completed=True,
            skipped=False,
        ),
    ]
    return PatientExecution(
        patient_id="P003",
        pathway_id="sequential_pathway",
        pathway_version="1.0",
        step_executions=step_executions,
        start_time=base_time,
        end_time=base_time + timedelta(minutes=150),
    )


@pytest.fixture
def temporal_violation_execution():
    """创建时限违反的执行记录（S2在S1完成后立即开始，不满足30分钟间隔）"""
    base_time = datetime(2024, 1, 1, 8, 0, 0)
    step_executions = [
        StepExecution(
            step_id="S1",
            actual_start=base_time,
            actual_end=base_time + timedelta(minutes=30),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S2",
            actual_start=base_time + timedelta(minutes=31),  # 只隔了1分钟，不满足30分钟min_gap
            actual_end=base_time + timedelta(minutes=91),
            completed=True,
            skipped=False,
        ),
        StepExecution(
            step_id="S3",
            actual_start=base_time + timedelta(minutes=91),
            actual_end=base_time + timedelta(minutes=211),
            completed=True,
            skipped=False,
        ),
    ]
    return PatientExecution(
        patient_id="P004",
        pathway_id="temporal_pathway",
        pathway_version="1.0",
        step_executions=step_executions,
        start_time=base_time,
        end_time=base_time + timedelta(minutes=211),
    )


@pytest.fixture
def complex_pathway():
    """创建一个复杂的路径（多约束）"""
    steps = [
        PathStep(id="S1", name="入院评估", duration_min=30),
        PathStep(id="S2", name="术前检查", duration_min=60, mutex_with=["S3", "S4"]),
        PathStep(id="S3", name="术前谈话", duration_min=30),
        PathStep(id="S4", name="签署同意书", duration_min=15),
        PathStep(id="S5", name="手术", duration_min=120, requires=["S2"]),
        PathStep(id="S6", name="麻醉复苏", duration_min=60, mutex_with=["S5"]),
        PathStep(id="S7", name="术后监测", duration_min=120, requires=["S5"]),
    ]
    constraints = [
        PathConstraint(type="temporal", source_step_id="S1", target_step_id="S2", min_gap=30),
        PathConstraint(type="temporal", source_step_id="S1", target_step_id="S3", min_gap=15),
        PathConstraint(type="mutex", source_step_id="S5", target_step_id="S6"),
    ]
    return PathDefinition(
        id="complex_pathway",
        name="复杂路径",
        version="1.0",
        steps=steps,
        constraints=constraints,
    )
