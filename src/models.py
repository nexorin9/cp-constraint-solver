"""临床路径约束求解器 - 数据模型"""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel, Field, field_validator


class PathStep(BaseModel):
    """路径步骤定义

    Args:
        id: 步骤唯一标识
        name: 步骤名称
        duration_min: 步骤持续时间（分钟）
        max_start_offset: 最晚开始时间偏移（分钟），从路径开始算起
        requires: 前置步骤ID列表（可选）
        mutex_with: 互斥步骤ID列表（可选）
    """
    id: str = Field(..., description="步骤唯一标识")
    name: str = Field(..., description="步骤名称")
    duration_min: int = Field(..., ge=0, description="步骤持续时间（分钟）")
    max_start_offset: Optional[int] = Field(None, ge=0, description="最晚开始时间偏移（分钟）")
    requires: list[str] = Field(default_factory=list, description="前置步骤ID列表")
    mutex_with: list[str] = Field(default_factory=list, description="互斥步骤ID列表")

    @field_validator('id', 'name')
    @classmethod
    def non_empty_string(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("ID和名称不能为空")
        return v.strip()

    @field_validator('requires', 'mutex_with')
    @classmethod
    def validate_step_ids(cls, v: list) -> list:
        for step_id in v:
            if not step_id or not step_id.strip():
                raise ValueError("步骤ID不能为空")
        return v


class PathConstraint(BaseModel):
    """路径约束定义

    Args:
        type: 约束类型 (temporal, mutex, sequential)
        source_step_id: 源步骤ID
        target_step_id: 目标步骤ID
        min_gap: 最小时间间隔（分钟）
        max_gap: 最大时间间隔（分钟）
        description: 约束描述
    """
    type: str = Field(..., description="约束类型: temporal, mutex, sequential")
    source_step_id: str = Field(..., description="源步骤ID")
    target_step_id: Optional[str] = Field(None, description="目标步骤ID")
    min_gap: Optional[int] = Field(None, ge=0, description="最小时间间隔（分钟）")
    max_gap: Optional[int] = Field(None, ge=0, description="最大时间间隔（分钟）")
    description: Optional[str] = Field(None, description="约束描述")

    @field_validator('type')
    @classmethod
    def validate_constraint_type(cls, v: str) -> str:
        allowed_types = {'temporal', 'mutex', 'sequential'}
        if v not in allowed_types:
            raise ValueError(f"约束类型必须是 {allowed_types} 之一")
        return v


class PathDefinition(BaseModel):
    """临床路径定义

    Args:
        id: 路径唯一标识
        name: 路径名称
        version: 版本号
        steps: 路径步骤列表
        constraints: 路径约束列表
        description: 路径描述
    """
    id: str = Field(..., description="路径唯一标识")
    name: str = Field(..., description="路径名称")
    version: str = Field(default="1.0", description="版本号")
    steps: list[PathStep] = Field(..., description="路径步骤列表")
    constraints: list[PathConstraint] = Field(default_factory=list, description="路径约束列表")
    description: Optional[str] = Field(None, description="路径描述")

    @field_validator('id', 'name')
    @classmethod
    def non_empty_string(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("ID和名称不能为空")
        return v.strip()

    def get_step(self, step_id: str) -> Optional[PathStep]:
        """根据步骤ID获取步骤定义"""
        for step in self.steps:
            if step.id == step_id:
                return step
        return None

    def get_step_ids(self) -> set[str]:
        """获取所有步骤ID集合"""
        return {step.id for step in self.steps}

    def validate_references(self) -> list[str]:
        """验证所有步骤引用是否存在，返回错误信息列表"""
        errors = []
        all_step_ids = self.get_step_ids()

        for step in self.steps:
            for req_id in step.requires:
                if req_id not in all_step_ids:
                    errors.append(f"步骤 {step.id} 的前置步骤 {req_id} 不存在")
            for mutex_id in step.mutex_with:
                if mutex_id not in all_step_ids:
                    errors.append(f"步骤 {step.id} 的互斥步骤 {mutex_id} 不存在")

        for constraint in self.constraints:
            if constraint.source_step_id not in all_step_ids:
                errors.append(f"约束引用的源步骤 {constraint.source_step_id} 不存在")
            if constraint.target_step_id and constraint.target_step_id not in all_step_ids:
                errors.append(f"约束引用的目标步骤 {constraint.target_step_id} 不存在")

        return errors

    def check_circular_dependencies(self) -> list[str]:
        """检测循环依赖，返回循环路径描述"""
        errors = []
        adjacency = {step.id: step.requires for step in self.steps}

        def has_cycle(node: str, visited: set, path: list) -> bool:
            visited.add(node)
            path.append(node)

            for neighbor in adjacency.get(node, []):
                if neighbor in path:
                    cycle_start = path.index(neighbor)
                    cycle_path = " -> ".join(path[cycle_start:] + [neighbor])
                    return True
                if neighbor not in visited:
                    if has_cycle(neighbor, visited, path):
                        return True

            path.pop()
            return False

        visited = set()
        for step_id in adjacency:
            if step_id not in visited:
                if has_cycle(step_id, visited, []):
                    errors.append(f"检测到循环依赖: {step_id}")

        return errors


class StepExecution(BaseModel):
    """单个步骤执行记录

    Args:
        step_id: 步骤ID
        planned_start: 计划开始时间
        planned_end: 计划结束时间
        actual_start: 实际开始时间
        actual_end: 实际结束时间
        completed: 是否完成
        skipped: 是否被跳过
    """
    step_id: str = Field(..., description="步骤ID")
    planned_start: Optional[datetime] = Field(None, description="计划开始时间")
    planned_end: Optional[datetime] = Field(None, description="计划结束时间")
    actual_start: Optional[datetime] = Field(None, description="实际开始时间")
    actual_end: Optional[datetime] = Field(None, description="实际结束时间")
    completed: bool = Field(default=False, description="是否完成")
    skipped: bool = Field(default=False, description="是否被跳过")

    def is_deviated(self) -> bool:
        """判断是否有偏差"""
        if self.skipped:
            return True
        if not self.completed:
            return True
        if self.actual_start and self.planned_start:
            # 允许前后30分钟弹性
            time_diff = abs((self.actual_start - self.planned_start).total_seconds() / 60)
            if time_diff > 30:
                return True
        if self.actual_end and self.planned_end:
            time_diff = abs((self.actual_end - self.planned_end).total_seconds() / 60)
            if time_diff > 30:
                return True
        return False

    def get_deviation_type(self) -> str:
        """获取偏差类型"""
        if self.skipped:
            return "跳步"
        if not self.completed:
            return "未完成"
        if self.actual_start and self.planned_start:
            time_diff = (self.actual_start - self.planned_start).total_seconds() / 60
            if time_diff > 30:
                return "超时"
        return "正常"


class PatientExecution(BaseModel):
    """患者路径执行记录

    Args:
        patient_id: 患者唯一标识
        pathway_id: 路径ID
        pathway_version: 路径版本
        step_executions: 步骤执行记录列表
        start_time: 路径开始时间
        end_time: 路径结束时间
    """
    patient_id: str = Field(..., description="患者唯一标识")
    pathway_id: str = Field(..., description="路径ID")
    pathway_version: str = Field(default="1.0", description="路径版本")
    step_executions: list[StepExecution] = Field(default_factory=list, description="步骤执行记录列表")
    start_time: Optional[datetime] = Field(None, description="路径开始时间")
    end_time: Optional[datetime] = Field(None, description="路径结束时间")

    @field_validator('patient_id', 'pathway_id')
    @classmethod
    def non_empty_string(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("患者ID和路径ID不能为空")
        return v.strip()

    def get_executed_step_ids(self) -> set[str]:
        """获取已执行的步骤ID集合"""
        return {se.step_id for se in self.step_executions if se.completed}

    def get_skipped_step_ids(self) -> set[str]:
        """获取被跳过的步骤ID集合"""
        return {se.step_id for se in self.step_executions if se.skipped}

    def get_completion_rate(self, total_steps: int) -> float:
        """计算完成率"""
        if total_steps == 0:
            return 0.0
        completed = len(self.get_executed_step_ids())
        skipped = len(self.get_skipped_step_ids())
        return (completed + skipped * 0.5) / total_steps


class ConstraintViolation(BaseModel):
    """约束违反记录

    Args:
        constraint: 违反的约束
        violated_steps: 涉及的步骤ID列表
        severity: 严重程度 (1-5)
        description: 违反描述
        suggestion: 整改建议
    """
    constraint_type: str = Field(..., description="约束类型")
    source_step_id: str = Field(..., description="源步骤ID")
    target_step_id: Optional[str] = Field(None, description="目标步骤ID")
    violated_steps: list[str] = Field(default_factory=list, description="涉及的步骤ID列表")
    severity: int = Field(..., ge=1, le=5, description="严重程度 (1-5)")
    description: str = Field(..., description="违反描述")
    suggestion: str = Field(..., description="整改建议")


class SolveResult(BaseModel):
    """求解结果

    Args:
        patient_id: 患者ID
        feasibility: 是否可行
        score: 约束满足度得分 (0-100)
        violations: 违反的约束列表
        mcs: 最小冲突集
        solving_time_ms: 求解耗时（毫秒）
    """
    patient_id: str = Field(..., description="患者ID")
    feasible: bool = Field(..., description="是否可行")
    score: float = Field(..., ge=0, le=100, description="约束满足度得分 (0-100)")
    violations: list[ConstraintViolation] = Field(default_factory=list, description="违反的约束列表")
    mcs: list[list[str]] = Field(default_factory=list, description="最小冲突集")
    solving_time_ms: float = Field(..., description="求解耗时（毫秒）")

    def get_deviation_count(self) -> int:
        """获取偏差数量"""
        return len(self.violations)

    def get_critical_violations(self) -> list[ConstraintViolation]:
        """获取严重程度>=4的违反"""
        return [v for v in self.violations if v.severity >= 4]
