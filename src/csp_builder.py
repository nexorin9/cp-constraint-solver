"""CP-SAT 约束模型构建器

将临床路径约束转换为 OR-Tools CP-SAT 模型：
- 步骤执行变量（0/1 表示完成）
- 开始时间整数变量
- 时限线性约束
- 互斥逻辑约束
"""

from typing import Optional, Any
from ortools.sat.python import cp_model
from src.models import (
    PathDefinition,
    PathStep,
    PathConstraint,
    PatientExecution,
    StepExecution,
)


class CSPBuilder:
    """CP-SAT 约束模型构建器"""

    def __init__(self, pathway: PathDefinition, execution: PatientExecution):
        """初始化构建器

        Args:
            pathway: 路径定义
            execution: 患者执行记录
        """
        self.pathway = pathway
        self.execution = execution
        self.model = cp_model.CpModel()

        # 变量存储：step_id -> BoolVar (是否完成)
        self.step_done: dict[str, cp_model.BoolVar] = {}

        # 变量存储：step_id -> IntVar (开始时间，单位：分钟)
        self.step_start: dict[str, cp_model.IntVar] = {}

        # 变量存储：step_id -> IntVar (结束时间，单位：分钟)
        self.step_end: dict[str, cp_model.IntVar] = {}

        # 时间范围：0 到 10000 分钟（约 7 天）
        self.time_max = 10000

        # 已添加的约束列表（用于归因）
        self.added_constraints: list[str] = []

        # 构建模型
        self._build_variables()
        self._add_temporal_constraints()
        self._add_mutex_constraints()
        self._add_sequential_constraints()

    def _build_variables(self) -> None:
        """定义变量：步骤完成标志和时间变量"""
        # 获取路径开始时间（如果是 datetime，转换为分钟偏移）
        path_start_offset = 0
        if self.execution.start_time:
            path_start_offset = 0  # 使用相对时间，从 0 开始

        for step in self.pathway.steps:
            step_id = step.id

            # 步骤完成标志（0/1）
            self.step_done[step_id] = self.model.new_bool_var(f"done_{step_id}")

            # 开始时间变量（分钟）
            self.step_start[step_id] = self.model.new_int_var(
                0, self.time_max, f"start_{step_id}"
            )

            # 结束时间变量（分钟）
            duration = step.duration_min
            self.step_end[step_id] = self.model.new_int_var(
                0, self.time_max, f"end_{step_id}"
            )

            # 约束：end = start + duration
            self.model.add(
                self.step_end[step_id] == self.step_start[step_id] + duration
            )

            # 如果实际执行已记录，设置实际值
            actual_execution = self._get_actual_execution(step_id)
            if actual_execution:
                self._apply_actual_execution(step_id, actual_execution)

    def _get_actual_execution(self, step_id: str) -> Optional[StepExecution]:
        """获取实际执行记录"""
        for se in self.execution.step_executions:
            if se.step_id == step_id:
                return se
        return None

    def _apply_actual_execution(self, step_id: str, actual: StepExecution) -> None:
        """根据实际执行记录设置变量值约束"""
        # 如果实际完成/跳过，设置 done 变量
        if actual.completed:
            self.model.add(self.step_done[step_id] == 1)

            # 设置实际开始时间（如果有）
            if actual.actual_start and actual.actual_end:
                # 计算实际持续时间
                duration_min = int(
                    (actual.actual_end - actual.actual_start).total_seconds() / 60
                )
                # 设置开始时间（相对路径开始）
                if self.execution.start_time:
                    start_offset = int(
                        (actual.actual_start - self.execution.start_time).total_seconds() / 60
                    )
                    self.model.add(self.step_start[step_id] == start_offset)
                # 注意：这里的 end 会由 _build_variables 中的约束自动计算

        if actual.skipped:
            self.model.add(self.step_done[step_id] == 0)
            # 跳过的步骤可以设为一个特殊状态

    def _add_temporal_constraints(self) -> None:
        """添加时限约束：step2.start >= step1.end + min_gap"""
        for constraint in self.pathway.constraints:
            if constraint.type == "temporal":
                source_id = constraint.source_step_id
                target_id = constraint.target_step_id

                if not target_id:
                    continue

                if source_id not in self.step_done or target_id not in self.step_done:
                    continue

                min_gap = constraint.min_gap or 0

                # 约束：如果 source 完成，则 target.start >= source.end + min_gap
                # 这通过逻辑等价实现：done_source => start_target >= end_source + min_gap
                # 即：not done_source OR start_target >= end_source + min_gap

                self.model.add(
                    self.step_start[target_id]
                    >= self.step_end[source_id] + min_gap
                ).only_enforce_if(self.step_done[source_id])

                self.added_constraints.append(
                    f"temporal: {source_id} -> {target_id} (min_gap={min_gap})"
                )

    def _add_mutex_constraints(self) -> None:
        """添加互斥约束：not (step_a.done and step_b.done)"""
        for step in self.pathway.steps:
            step_id = step.id

            for mutex_id in step.mutex_with:
                if mutex_id not in self.step_done:
                    continue

                # 互斥约束：不能同时完成
                # not (done_a and done_b) <=> done_a + done_b <= 1
                self.model.add(
                    self.step_done[step_id] + self.step_done[mutex_id] <= 1
                )

                self.added_constraints.append(f"mutex: {step_id} <-> {mutex_id}")

        # 也处理显式定义的互斥约束
        for constraint in self.pathway.constraints:
            if constraint.type == "mutex":
                source_id = constraint.source_step_id
                target_id = constraint.target_step_id

                if not target_id:
                    continue

                if source_id not in self.step_done or target_id not in self.step_done:
                    continue

                self.model.add(
                    self.step_done[source_id] + self.step_done[target_id] <= 1
                )

                self.added_constraints.append(
                    f"mutex (explicit): {source_id} <-> {target_id}"
                )

    def _add_sequential_constraints(self) -> None:
        """添加顺序约束：步骤必须按顺序完成"""
        for step in self.pathway.steps:
            step_id = step.id

            # 处理前置要求（requires）
            for req_id in step.requires:
                if req_id not in self.step_done:
                    continue

                # 约束：req 完成之后才能开始当前步骤
                # start_step >= end_req
                self.model.add(
                    self.step_start[step_id] >= self.step_end[req_id]
                ).only_enforce_if(self.step_done[step_id])

                # 或者简单约束：req 必须先完成
                # done_step => done_req
                self.model.add(
                    self.step_done[step_id] <= self.step_done[req_id]
                )

                self.added_constraints.append(f"sequential: {req_id} -> {step_id}")

        # 处理显式定义的顺序约束
        for constraint in self.pathway.constraints:
            if constraint.type == "sequential":
                source_id = constraint.source_step_id
                target_id = constraint.target_step_id

                if not target_id:
                    continue

                if source_id not in self.step_done or target_id not in self.step_done:
                    continue

                min_gap = constraint.min_gap or 0

                # target 必须在 source 之后开始
                self.model.add(
                    self.step_start[target_id] >= self.step_end[source_id] + min_gap
                )

                self.added_constraints.append(
                    f"sequential (explicit): {source_id} -> {target_id}"
                )

    def get_model(self) -> cp_model.CpModel:
        """获取构建好的 CP 模型"""
        return self.model

    def get_step_done_var(self, step_id: str) -> Optional[Any]:
        """获取步骤完成变量"""
        return self.step_done.get(step_id)

    def get_step_start_var(self, step_id: str) -> Optional[Any]:
        """获取步骤开始时间变量"""
        return self.step_start.get(step_id)

    def get_step_end_var(self, step_id: str) -> Optional[Any]:
        """获取步骤结束时间变量"""
        return self.step_end.get(step_id)

    def get_all_variables(self) -> dict[str, any]:
        """获取所有变量（用于调试）"""
        return {
            "step_done": self.step_done,
            "step_start": self.step_start,
            "step_end": self.step_end,
        }

    def get_added_constraints(self) -> list[str]:
        """获取已添加的约束列表"""
        return self.added_constraints


def build_csp_model(
    pathway: PathDefinition, execution: PatientExecution
) -> CSPBuilder:
    """构建 CP-SAT 模型的便捷函数

    Args:
        pathway: 路径定义
        execution: 患者执行记录

    Returns:
        CSPBuilder 实例
    """
    return CSPBuilder(pathway, execution)
