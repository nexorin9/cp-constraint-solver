"""CP-SAT 求解器

封装 OR-Tools CP-SAT 求解器，对给定 PathDefinition 和 PatientExecution：
- 计算约束满足度得分 (0-100)
- 找出违反的约束集合
- 输出最小冲突集 (MCS) 用于归因
- 处理无解情况 (infeasible) 的归因报告
"""

import time
from typing import Optional

from ortools.sat.python import cp_model

from src.models import (
    PathDefinition,
    PatientExecution,
    StepExecution,
    ConstraintViolation,
    SolveResult,
)
from src.csp_builder import CSPBuilder


class ConstraintSolver:
    """CP-SAT 约束求解器"""

    # 约束违反的默认严重程度
    DEFAULT_SEVERITY = 3

    # 严重程度映射：约束类型 -> 基础严重程度
    SEVERITY_MAP = {
        "temporal": 3,  # 时限违反
        "mutex": 4,  # 互斥违反（高风险）
        "sequential": 2,  # 顺序违反
    }

    def __init__(self, pathway: PathDefinition, execution: PatientExecution):
        """初始化求解器

        Args:
            pathway: 路径定义
            execution: 患者执行记录
        """
        self.pathway = pathway
        self.execution = execution
        self.csp_builder = CSPBuilder(pathway, execution)
        self.model = self.csp_builder.get_model()
        self.solver = cp_model.CpModel()
        self._solver_instance = None

    def _create_solver_instance(self) -> cp_model.CpSolver:
        """创建 CP-SAT 求解器实例"""
        return cp_model.CpSolver()

    def solve(self, time_limit_ms: int = 5000) -> SolveResult:
        """求解 CP-SAT 模型

        Args:
            time_limit_ms: 时间限制（毫秒）

        Returns:
            SolveResult: 求解结果
        """
        start_time = time.time()

        solver = self._create_solver_instance()
        solver.parameters.max_time_in_seconds = time_limit_ms / 1000

        # 求解模型
        status = solver.Solve(self.model)

        solving_time_ms = (time.time() - start_time) * 1000

        if status == cp_model.INFEASIBLE:
            return self._handle_infeasible(solving_time_ms)

        if status in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            return self._handle_solution(solver, solving_time_ms)

        # 未找到解（如超时）
        return self._handle_unknown(status, solving_time_ms)

    def _handle_infeasible(self, solving_time_ms: float) -> SolveResult:
        """处理无解情况

        Args:
            solving_time_ms: 求解耗时

        Returns:
            SolveResult: 无解结果及归因
        """
        # 尝试获取最小冲突集
        mcs = self._find_mcs_approximate()

        # 生成归因报告
        violations = self._generate_infeasibility_violations()

        return SolveResult(
            patient_id=self.execution.patient_id,
            feasible=False,
            score=0.0,
            violations=violations,
            mcs=mcs,
            solving_time_ms=solving_time_ms,
        )

    def _handle_solution(
        self, solver: cp_model.CpSolver, solving_time_ms: float
    ) -> SolveResult:
        """处理找到解的情况

        Args:
            solver: CP-SAT 求解器实例
            solving_time_ms: 求解耗时

        Returns:
            SolveResult: 解结果及违反约束
        """
        # 计算约束满足度评分
        score = self._calculate_satisfaction_score(solver)

        # 收集违反的约束
        violations = self._collect_violations(solver)

        # 近似最小冲突集
        mcs = self._find_mcs_approximate()

        return SolveResult(
            patient_id=self.execution.patient_id,
            feasible=True,
            score=score,
            violations=violations,
            mcs=mcs,
            solving_time_ms=solving_time_ms,
        )

    def _handle_unknown(
        self, status: int, solving_time_ms: float
    ) -> SolveResult:
        """处理未知状态（如超时）

        Args:
            status: 求解器状态
            solving_time_ms: 求解耗时

        Returns:
            SolveResult: 未知状态结果
        """
        violations = self._collect_violations_from_model()

        # 估算评分
        score = self._estimate_score_from_violations(len(violations))

        return SolveResult(
            patient_id=self.execution.patient_id,
            feasible=None,  # 未知
            score=score,
            violations=violations,
            mcs=[],
            solving_time_ms=solving_time_ms,
        )

    def _calculate_satisfaction_score(
        self, solver: cp_model.CpSolver
    ) -> float:
        """计算约束满足度评分 (0-100)

        基于实际执行与约束的符合程度：
        - 无违反: 100分
        - 每个违反根据严重程度扣分

        Args:
            solver: CP-SAT 求解器实例

        Returns:
            float: 评分 (0-100)
        """
        total_penalty = 0
        max_penalty = 100

        # 评估每个约束的违反情况
        for step in self.pathway.steps:
            step_id = step.id

            # 检查互斥约束违反
            for mutex_id in step.mutex_with:
                if mutex_id not in self.csp_builder.step_done:
                    continue

                done_step = solver.value(self.csp_builder.step_done[step_id])
                done_mutex = solver.value(self.csp_builder.step_done[mutex_id])

                if done_step == 1 and done_mutex == 1:
                    # 互斥违反：严重程度 4
                    total_penalty += self.SEVERITY_MAP["mutex"]

            # 检查前置约束违反（顺序）
            for req_id in step.requires:
                if req_id not in self.csp_builder.step_done:
                    continue

                done_step = solver.value(self.csp_builder.step_done[step_id])
                done_req = solver.value(self.csp_builder.step_done[req_id])

                if done_step == 1 and done_req == 0:
                    # 前置未完成但当前步骤已完成
                    total_penalty += self.SEVERITY_MAP["sequential"]

        # 检查时限约束违反
        for constraint in self.pathway.constraints:
            if constraint.type == "temporal":
                source_id = constraint.source_step_id
                target_id = constraint.target_step_id

                if not target_id or source_id not in self.csp_builder.step_done:
                    continue

                done_source = solver.value(self.csp_builder.step_done[source_id])
                if done_source == 1:
                    start_target = solver.value(
                        self.csp_builder.step_start[target_id]
                    )
                    end_source = solver.value(self.csp_builder.step_end[source_id])
                    min_gap = constraint.min_gap or 0

                    if start_target < end_source + min_gap:
                        # 时限违反
                        total_penalty += self.SEVERITY_MAP["temporal"]

        # 检查步骤完成情况（跳步、未完成）
        executed_ids = self.execution.get_executed_step_ids()
        skipped_ids = self.execution.get_skipped_step_ids()
        all_step_ids = self.pathway.get_step_ids()

        for step_id in all_step_ids:
            actual_exec = self._get_actual_execution(step_id)
            if actual_exec:
                if actual_exec.skipped:
                    total_penalty += 2  # 跳步扣分
                elif not actual_exec.completed:
                    total_penalty += 1  # 未完成扣分

        # 计算最终评分
        score = max(0.0, max_penalty - total_penalty)
        return score

    def _collect_violations(
        self, solver: cp_model.CpSolver
    ) -> list[ConstraintViolation]:
        """收集违反的约束

        Args:
            solver: CP-SAT 求解器实例

        Returns:
            list[ConstraintViolation]: 违反约束列表
        """
        violations = []

        # 检查互斥约束违反
        for step in self.pathway.steps:
            step_id = step.id

            for mutex_id in step.mutex_with:
                if mutex_id not in self.csp_builder.step_done:
                    continue

                done_step = solver.value(self.csp_builder.step_done[step_id])
                done_mutex = solver.value(self.csp_builder.step_done[mutex_id])

                if done_step == 1 and done_mutex == 1:
                    step_name = self.pathway.get_step(step_id).name
                    mutex_name = self.pathway.get_step(mutex_id).name

                    violations.append(
                        ConstraintViolation(
                            constraint_type="mutex",
                            source_step_id=step_id,
                            target_step_id=mutex_id,
                            violated_steps=[step_id, mutex_id],
                            severity=self.SEVERITY_MAP["mutex"],
                            description=f"步骤「{step_name}」与「{mutex_name}」为互斥步骤，但同时执行",
                            suggestion=f"请确保「{step_name}」和「{mutex_name}」不同时执行",
                        )
                    )

        # 检查顺序约束违反
        for step in self.pathway.steps:
            step_id = step.id

            for req_id in step.requires:
                if req_id not in self.csp_builder.step_done:
                    continue

                done_step = solver.value(self.csp_builder.step_done[step_id])
                done_req = solver.value(self.csp_builder.step_done[req_id])

                if done_step == 1 and done_req == 0:
                    step_name = self.pathway.get_step(step_id).name
                    req_name = self.pathway.get_step(req_id).name

                    violations.append(
                        ConstraintViolation(
                            constraint_type="sequential",
                            source_step_id=step_id,
                            target_step_id=req_id,
                            violated_steps=[step_id, req_id],
                            severity=self.SEVERITY_MAP["sequential"],
                            description=f"步骤「{step_name}」的前置步骤「{req_name}」未完成",
                            suggestion=f"请先完成「{req_name}」后再执行「{step_name}」",
                        )
                    )

        # 检查时限约束违反
        for constraint in self.pathway.constraints:
            if constraint.type == "temporal":
                source_id = constraint.source_step_id
                target_id = constraint.target_step_id

                if not target_id or source_id not in self.csp_builder.step_done:
                    continue

                done_source = solver.value(self.csp_builder.step_done[source_id])
                if done_source == 1:
                    start_target = solver.value(
                        self.csp_builder.step_start[target_id]
                    )
                    end_source = solver.value(self.csp_builder.step_end[source_id])
                    min_gap = constraint.min_gap or 0

                    if start_target < end_source + min_gap:
                        source_name = self.pathway.get_step(source_id).name
                        target_name = self.pathway.get_step(target_id).name

                        violations.append(
                            ConstraintViolation(
                                constraint_type="temporal",
                                source_step_id=source_id,
                                target_step_id=target_id,
                                violated_steps=[source_id, target_id],
                                severity=self.SEVERITY_MAP["temporal"],
                                description=f"步骤「{target_name}」应在「{source_name}」完成后{min_gap}分钟内开始，当前提前了{end_source + min_gap - start_target}分钟",
                                suggestion=f"请在「{source_name}」完成后至少{min_gap}分钟后再开始「{target_name}」",
                            )
                        )

        # 检查跳步/未完成
        for step in self.pathway.steps:
            step_id = step.id
            actual_exec = self._get_actual_execution(step_id)

            if actual_exec:
                if actual_exec.skipped:
                    step_name = step.name
                    violations.append(
                        ConstraintViolation(
                            constraint_type="skip",
                            source_step_id=step_id,
                            target_step_id=None,
                            violated_steps=[step_id],
                            severity=2,
                            description=f"步骤「{step_name}」被跳过",
                            suggestion=f"请确认是否需要补充执行「{step_name}」",
                        )
                    )
                elif not actual_exec.completed:
                    step_name = step.name
                    violations.append(
                        ConstraintViolation(
                            constraint_type="incomplete",
                            source_step_id=step_id,
                            target_step_id=None,
                            violated_steps=[step_id],
                            severity=1,
                            description=f"步骤「{step_name}」未完成",
                            suggestion=f"请完成步骤「{step_name}」",
                        )
                    )

        return violations

    def _collect_violations_from_model(self) -> list[ConstraintViolation]:
        """从模型中收集约束违反（用于无法求解的情况）

        Returns:
            list[ConstraintViolation]: 违反约束列表
        """
        violations = []
        executed_ids = self.execution.get_executed_step_ids()
        skipped_ids = self.execution.get_skipped_step_ids()

        # 检查跳步
        for step in self.pathway.steps:
            step_id = step.id
            if step_id in skipped_ids:
                violations.append(
                    ConstraintViolation(
                        constraint_type="skip",
                        source_step_id=step_id,
                        target_step_id=None,
                        violated_steps=[step_id],
                        severity=2,
                        description=f"步骤「{step.name}」被跳过",
                        suggestion=f"请确认是否需要补充执行「{step.name}」",
                    )
                )

        return violations

    def _generate_infeasibility_violations(self) -> list[ConstraintViolation]:
        """生成无解情况的归因违反记录

        Returns:
            list[ConstraintViolation]: 归因违反列表
        """
        violations = []

        # 分析冲突约束
        conflicting_pairs = self._find_conflicting_constraints()

        for source_id, target_id in conflicting_pairs:
            source_step = self.pathway.get_step(source_id)
            target_step = self.pathway.get_step(target_id)

            if source_step and target_step:
                violations.append(
                    ConstraintViolation(
                        constraint_type="infeasibility",
                        source_step_id=source_id,
                        target_step_id=target_id,
                        violated_steps=[source_id, target_id],
                        severity=5,
                        description=f"步骤「{source_step.name}」与「{target_step.name}」存在逻辑冲突，导致路径无法完成",
                        suggestion=f"请检查步骤「{source_step.name}」和「{target_step.name}」的定义和执行顺序",
                    )
                )

        return violations

    def _find_conflicting_constraints(self) -> list[tuple[str, str]]:
        """找出冲突的约束对

        Returns:
            list[tuple[str, str]]: 冲突的 (source_id, target_id) 对
        """
        conflicts = []

        # 检查互斥与同时完成的冲突
        executed_ids = self.execution.get_executed_step_ids()

        for step in self.pathway.steps:
            step_id = step.id
            if step_id not in executed_ids:
                continue

            for mutex_id in step.mutex_with:
                if mutex_id in executed_ids:
                    # 两者都完成了，但应该是互斥的
                    conflicts.append((step_id, mutex_id))

        return conflicts

    def _find_mcs_approximate(self) -> list[list[str]]:
        """近似求解最小冲突集 (MCS)

        使用贪婪删除法：
        1. 从所有违反的约束开始
        2. 尝试删除每个约束，看是否仍然无解
        3. 如果是，则该约束是冗余的，可以从 MCS 中删除
        4. 重复直到没有冗余约束

        Returns:
            list[list[str]]: 最小冲突集，每个元素是步骤ID列表
        """
        violations = self._collect_violations_from_model()
        if not violations:
            return []

        # 获取所有涉及的步骤
        all_steps = set()
        for v in violations:
            all_steps.update(v.violated_steps)

        # 贪婪简化：尝试删除每个步骤，看是否仍然冲突
        mcs = [list(all_steps)]

        for step_id in list(all_steps):
            # 尝试删除当前步骤
            remaining_steps = [s for s in all_steps if s != step_id]

            if not remaining_steps:
                continue

            # 检查剩余步骤是否仍然冲突
            if self._is_conflict_subset(remaining_steps):
                # 仍然冲突，可以删除
                all_steps = set(remaining_steps)
                mcs[-1] = list(all_steps)

        return mcs

    def _is_conflict_subset(self, step_ids: set[str]) -> bool:
        """检查给定的步骤集合是否仍然存在冲突

        Args:
            step_ids: 步骤ID集合

        Returns:
            bool: 是否冲突
        """
        # 检查互斥约束
        for step_id in step_ids:
            step = self.pathway.get_step(step_id)
            if not step:
                continue

            for mutex_id in step.mutex_with:
                if mutex_id in step_ids:
                    # 互斥步骤都在集合中
                    return True

        # 检查顺序约束（检查是否有环）
        if self._has_cycle_in_subset(step_ids):
            return True

        return False

    def _has_cycle_in_subset(self, step_ids: set[str]) -> bool:
        """检查步骤集合中是否存在循环依赖

        Args:
            step_ids: 步骤ID集合

        Returns:
            bool: 是否存在循环
        """
        # 构建子图的邻接表
        adjacency = {}
        for step_id in step_ids:
            step = self.pathway.get_step(step_id)
            if step:
                adjacency[step_id] = [
                    req for req in step.requires if req in step_ids
                ]

        # DFS 检测环
        visited = set()
        rec_stack = set()

        def dfs(node: str) -> bool:
            visited.add(node)
            rec_stack.add(node)

            for neighbor in adjacency.get(node, []):
                if neighbor not in visited:
                    if dfs(neighbor):
                        return True
                elif neighbor in rec_stack:
                    return True

            rec_stack.remove(node)
            return False

        for node in step_ids:
            if node not in visited:
                if dfs(node):
                    return True

        return False

    def _estimate_score_from_violations(self, violation_count: int) -> float:
        """根据违反数量估算评分

        Args:
            violation_count: 违反数量

        Returns:
            float: 估算评分
        """
        # 每个违反平均扣 10 分
        score = max(0.0, 100.0 - violation_count * 10)
        return score

    def _get_actual_execution(self, step_id: str) -> Optional[StepExecution]:
        """获取实际执行记录

        Args:
            step_id: 步骤ID

        Returns:
            Optional[StepExecution]: 执行记录
        """
        for se in self.execution.step_executions:
            if se.step_id == step_id:
                return se
        return None


def solve_pathway(
    pathway: PathDefinition, execution: PatientExecution, time_limit_ms: int = 5000
) -> SolveResult:
    """求解路径约束满足度的便捷函数

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        time_limit_ms: 时间限制（毫秒）

    Returns:
        SolveResult: 求解结果
    """
    solver = ConstraintSolver(pathway, execution)
    return solver.solve(time_limit_ms)
