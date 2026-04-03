"""路径偏差归因解释生成器

根据违反的约束集合，生成符合院内习惯的整改建议描述。
输出格式贴近医院质控/医保办台账风格，便于科主任和医保办人员理解。
"""

from typing import Optional
from datetime import datetime, timedelta

from src.models import (
    PathDefinition,
    PatientExecution,
    ConstraintViolation,
    SolveResult,
    StepExecution,
)


class ViolationExplainer:
    """约束违反归因解释生成器"""

    # 偏差类型的中文名称映射
    DEVIATION_TYPE_NAMES = {
        "mutex": "互斥违反",
        "temporal": "时限偏差",
        "sequential": "顺序偏差",
        "skip": "跳步",
        "incomplete": "未完成",
        "infeasibility": "逻辑冲突",
    }

    # 严重程度等级描述
    SEVERITY_LEVELS = {
        1: "轻微",
        2: "一般",
        3: "较重",
        4: "严重",
        5: "危急",
    }

    def __init__(self, pathway: PathDefinition, execution: PatientExecution):
        """初始化归因解释器

        Args:
            pathway: 路径定义
            execution: 患者执行记录
        """
        self.pathway = pathway
        self.execution = execution

    def explain_violation(
        self, violation: ConstraintViolation
    ) -> str:
        """生成单个违反的详细解释

        Args:
            violation: 约束违反记录

        Returns:
            str: 违反详情描述
        """
        step_names = self._get_step_names(violation.violated_steps)
        dev_type = self.DEVIATION_TYPE_NAMES.get(
            violation.constraint_type, violation.constraint_type
        )
        severity_desc = self.SEVERITY_LEVELS.get(
            violation.severity, str(violation.severity)
        )

        base_info = f"【{dev_type}】{' / '.join(step_names)}（{severity_desc}）"

        # 根据违反类型添加详细信息
        if violation.constraint_type == "mutex":
            return self._explain_mutex(violation, base_info)
        elif violation.constraint_type == "temporal":
            return self._explain_temporal(violation, base_info)
        elif violation.constraint_type == "sequential":
            return self._explain_sequential(violation, base_info)
        elif violation.constraint_type == "skip":
            return self._explain_skip(violation, base_info)
        elif violation.constraint_type == "incomplete":
            return self._explain_incomplete(violation, base_info)
        elif violation.constraint_type == "infeasibility":
            return self._explain_infeasibility(violation, base_info)
        else:
            return base_info

    def _explain_mutex(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释互斥违反

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 互斥违反详情
        """
        source_step = self.pathway.get_step(violation.source_step_id)
        target_step = self.pathway.get_step(violation.target_step_id) if violation.target_step_id else None

        detail = f"{base_info}\n"
        detail += f"  违反描述：步骤「{source_step.name}」与"

        if target_step:
            detail += f"「{target_step.name}」为互斥步骤，"
        else:
            detail += f"其互斥步骤"

        # 获取实际执行时间
        source_exec = self._get_step_execution(violation.source_step_id)
        if source_exec and source_exec.actual_start and source_exec.actual_end:
            detail += f"\n  实际情况：「{source_step.name}」执行时段："
            detail += f"{source_exec.actual_start.strftime('%H:%M')}-"
            detail += f"{source_exec.actual_end.strftime('%H:%M')}"

            if target_step:
                target_exec = self._get_step_execution(violation.target_step_id)
                if target_exec and target_exec.actual_start:
                    detail += f"\n            「{target_step.name}」执行时段："
                    detail += f"{target_exec.actual_start.strftime('%H:%M')}-"
                    if target_exec.actual_end:
                        detail += f"{target_exec.actual_end.strftime('%H:%M')}"
                    else:
                        detail += "（未结束）"

        return detail

    def _explain_temporal(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释时限违反

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 时限违反详情
        """
        source_step = self.pathway.get_step(violation.source_step_id)
        target_step = self.pathway.get_step(violation.target_step_id) if violation.target_step_id else None

        min_gap = 0
        for c in self.pathway.constraints:
            if (c.type == "temporal" and
                c.source_step_id == violation.source_step_id and
                c.target_step_id == violation.target_step_id):
                min_gap = c.min_gap or 0
                break

        detail = f"{base_info}\n"
        detail += f"  违反描述："

        if target_step:
            detail += f"「{target_step.name}」应在「{source_step.name}」"
            detail += f"完成后{min_gap}分钟内开始"
        else:
            detail += f"从「{source_step.name}」开始的时限要求未满足"

        # 获取实际执行时间差
        source_exec = self._get_step_execution(violation.source_step_id)
        target_exec = self._get_step_execution(violation.target_step_id) if violation.target_step_id else None

        if source_exec and source_exec.actual_end and target_exec and target_exec.actual_start:
            time_diff_minutes = int(
                (target_exec.actual_start - source_exec.actual_end).total_seconds() / 60
            )
            if time_diff_minutes < 0:
                detail += f"\n  实际情况：提前了{abs(time_diff_minutes)}分钟"
            elif time_diff_minutes < min_gap:
                detail += f"\n  实际情况：间隔{time_diff_minutes}分钟（不足{min_gap}分钟）"
            else:
                detail += f"\n  实际情况：间隔{time_diff_minutes}分钟"

        return detail

    def _explain_sequential(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释顺序违反

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 顺序违反详情
        """
        source_step = self.pathway.get_step(violation.source_step_id)
        target_step = self.pathway.get_step(violation.target_step_id) if violation.target_step_id else None

        detail = f"{base_info}\n"
        detail += f"  违反描述："

        if target_step:
            detail += f"「{target_step.name}」的前置步骤「{source_step.name}」未完成"
        else:
            detail += f"「{source_step.name}」的前置条件未满足"

        # 检查前置步骤是否被跳过
        source_exec = self._get_step_execution(violation.source_step_id)
        if source_exec:
            if source_exec.skipped:
                detail += f"\n  原因分析：前置步骤「{source_step.name}」已被跳过"
            elif not source_exec.completed:
                detail += f"\n  原因分析：前置步骤「{source_step.name}」未完成"

        return detail

    def _explain_skip(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释跳步违反

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 跳步违反详情
        """
        step = self.pathway.get_step(violation.source_step_id)

        detail = f"{base_info}\n"
        detail += f"  违反描述：步骤「{step.name}」被跳过"

        # 检查该步骤是否有后续依赖
        dependent_steps = []
        for s in self.pathway.steps:
            if violation.source_step_id in s.requires:
                dependent_steps.append(s.name)

        if dependent_steps:
            detail += f"\n  影响说明：该步骤是以下步骤的前置："
            detail += f"{'、'.join(dependent_steps)}"

        return detail

    def _explain_incomplete(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释未完成违反

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 未完成违反详情
        """
        step = self.pathway.get_step(violation.source_step_id)
        exec_ = self._get_step_execution(violation.source_step_id)

        detail = f"{base_info}\n"
        detail += f"  违反描述：步骤「{step.name}」未完成"

        if exec_ and exec_.actual_start:
            if exec_.actual_end is None:
                detail += f"\n  实际情况：已开始执行（{exec_.actual_start.strftime('%H:%M')}），但未结束"
            else:
                duration = int((exec_.actual_end - exec_.actual_start).total_seconds() / 60)
                detail += f"\n  实际耗时：{duration}分钟"

        return detail

    def _explain_infeasibility(
        self, violation: ConstraintViolation, base_info: str
    ) -> str:
        """解释逻辑冲突（无解情况）

        Args:
            violation: 约束违反记录
            base_info: 基础信息

        Returns:
            str: 逻辑冲突详情
        """
        source_step = self.pathway.get_step(violation.source_step_id)
        target_step = self.pathway.get_step(violation.target_step_id) if violation.target_step_id else None

        detail = f"{base_info}\n"
        detail += f"  冲突描述："

        if source_step and target_step:
            detail += f"「{source_step.name}」与「{target_step.name}」存在逻辑冲突"
        elif source_step:
            detail += f"「{source_step.name}」与其他约束存在逻辑冲突"

        detail += f"\n  影响说明：该路径在当前约束条件下无法完成求解"

        return detail

    def generate_suggestions(
        self, violations: list[ConstraintViolation]
    ) -> list[str]:
        """生成整改建议列表

        Args:
            violations: 违反约束列表

        Returns:
            list[str]: 整改建议列表
        """
        suggestions = []
        seen = set()

        for v in violations:
            suggestion = v.suggestion
            if suggestion not in seen:
                seen.add(suggestion)
                suggestions.append(suggestion)

        return suggestions

    def format_violation_report(
        self, result: SolveResult
    ) -> str:
        """格式化违反报告（符合院内台账风格）

        Args:
            result: 求解结果

        Returns:
            str: 格式化报告文本
        """
        lines = []
        lines.append("=" * 60)
        lines.append(f"患者ID：{result.patient_id}")
        lines.append(f"路径名称：{self.pathway.name}（版本：{self.pathway.version}）")
        lines.append(f"评估时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        lines.append("=" * 60)

        # 评分概览
        lines.append("\n【约束满足度评估】")
        lines.append(f"  综合得分：{result.score:.1f} / 100")
        lines.append(f"  可行性：{'是' if result.feasible else '否'}")
        lines.append(f"  偏差数量：{result.get_deviation_count()} 项")

        critical = result.get_critical_violations()
        if critical:
            lines.append(f"  严重偏差：{len(critical)} 项（需重点关注）")

        # 偏差明细
        if result.violations:
            lines.append("\n【偏差明细】")
            for i, v in enumerate(result.violations, 1):
                lines.append(f"\n  {i}. {self.explain_violation(v)}")
                lines.append(f"     整改建议：{v.suggestion}")

        # 整改建议汇总
        suggestions = self.generate_suggestions(result.violations)
        if suggestions:
            lines.append("\n【整改建议汇总】")
            for i, s in enumerate(suggestions, 1):
                lines.append(f"  {i}. {s}")

        # MCS 最小冲突集
        if result.mcs:
            lines.append("\n【最小冲突集】")
            for i, conflict in enumerate(result.mcs, 1):
                step_names = self._get_step_names(conflict)
                lines.append(f"  冲突{i}：{' -> '.join(step_names)}")

        lines.append("\n" + "=" * 60)
        return "\n".join(lines)

    def _get_step_names(self, step_ids: list[str]) -> list[str]:
        """获取步骤名称列表

        Args:
            step_ids: 步骤ID列表

        Returns:
            list[str]: 步骤名称列表
        """
        names = []
        for step_id in step_ids:
            step = self.pathway.get_step(step_id)
            if step:
                names.append(step.name)
            else:
                names.append(step_id)
        return names

    def _get_step_execution(self, step_id: str) -> Optional[StepExecution]:
        """获取步骤执行记录

        Args:
            step_id: 步骤ID

        Returns:
            Optional[StepExecution]: 执行记录
        """
        for se in self.execution.step_executions:
            if se.step_id == step_id:
                return se
        return None


def explain_result(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
) -> str:
    """生成求解结果的归因解释

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果

    Returns:
        str: 归因解释文本
    """
    explainer = ViolationExplainer(pathway, execution)
    return explainer.format_violation_report(result)


def get_quick_summary(result: SolveResult) -> str:
    """获取快速摘要

    Args:
        result: 求解结果

    Returns:
        str: 快速摘要文本
    """
    score = result.score
    deviation_count = result.get_deviation_count()
    critical_count = len(result.get_critical_violations())

    if score >= 90:
        status = "优秀"
    elif score >= 70:
        status = "良好"
    elif score >= 50:
        status = "一般"
    elif score >= 30:
        status = "较差"
    else:
        status = "不合格"

    summary = f"得分{score:.0f}（{status}），偏差{deviation_count}项"
    if critical_count > 0:
        summary += f"，其中严重偏差{critical_count}项"

    return summary
