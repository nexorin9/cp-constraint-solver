"""单元测试：explainer 模块"""

from src.explainer import (
    ViolationExplainer,
    explain_result,
    get_quick_summary,
)
from src.solver import solve_pathway
from src.models import (
    ConstraintViolation,
    SolveResult,
)


class TestViolationExplainer:
    """测试 ViolationExplainer 类"""

    def test_explainer_initialization(self, simple_pathway, normal_execution):
        """测试归因解释器初始化"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        assert explainer.pathway == simple_pathway
        assert explainer.execution == normal_execution

    def test_explain_mutex_violation(self, pathway_with_mutex, mutex_violation_execution):
        """测试互斥违反解释"""
        solver = solve_pathway(pathway_with_mutex, mutex_violation_execution)
        explainer = ViolationExplainer(pathway_with_mutex, mutex_violation_execution)

        mutex_violations = [v for v in solver.violations if v.constraint_type == "mutex"]
        if mutex_violations:
            explanation = explainer.explain_violation(mutex_violations[0])
            assert "互斥" in explanation or "mutex" in explanation.lower()

    def test_explain_skip_violation(self, pathway_with_sequential, skip_violation_execution):
        """测试跳步违反解释"""
        solver = solve_pathway(pathway_with_sequential, skip_violation_execution)
        explainer = ViolationExplainer(pathway_with_sequential, skip_violation_execution)

        skip_violations = [v for v in solver.violations if v.constraint_type == "skip"]
        if skip_violations:
            explanation = explainer.explain_violation(skip_violations[0])
            assert "跳步" in explanation or "跳过" in explanation

    def test_generate_suggestions(self, pathway_with_mutex, mutex_violation_execution):
        """测试生成整改建议"""
        solver = solve_pathway(pathway_with_mutex, mutex_violation_execution)
        explainer = ViolationExplainer(pathway_with_mutex, mutex_violation_execution)

        suggestions = explainer.generate_suggestions(solver.violations)
        assert isinstance(suggestions, list)

    def test_generate_suggestions_deduplication(self, simple_pathway):
        """测试整改建议去重"""
        explainer = ViolationExplainer(simple_pathway, simple_pathway)  # 临时借用

        # 创建重复的建议
        violations = [
            ConstraintViolation(
                constraint_type="mutex",
                source_step_id="S1",
                target_step_id="S2",
                violated_steps=["S1", "S2"],
                severity=4,
                description="Test",
                suggestion="建议1",
            ),
            ConstraintViolation(
                constraint_type="mutex",
                source_step_id="S1",
                target_step_id="S3",
                violated_steps=["S1", "S3"],
                severity=4,
                description="Test",
                suggestion="建议1",  # 重复
            ),
            ConstraintViolation(
                constraint_type="mutex",
                source_step_id="S2",
                target_step_id="S3",
                violated_steps=["S2", "S3"],
                severity=4,
                description="Test",
                suggestion="建议2",
            ),
        ]

        suggestions = explainer.generate_suggestions(violations)
        # 应该去重，只有2个建议
        assert len(suggestions) == 2

    def test_format_violation_report(self, pathway_with_mutex, mutex_violation_execution):
        """测试格式化违反报告"""
        solver = solve_pathway(pathway_with_mutex, mutex_violation_execution)
        explainer = ViolationExplainer(pathway_with_mutex, mutex_violation_execution)

        report = explainer.format_violation_report(solver)

        assert "患者ID" in report
        assert "P002" in report  # mutex_violation_execution 的患者ID
        assert "约束满足度评估" in report or "得分" in report

    def test_format_report_with_no_violations(self, simple_pathway, normal_execution):
        """测试无违反时的报告格式"""
        solver = solve_pathway(simple_pathway, normal_execution)
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        report = explainer.format_violation_report(solver)

        assert "患者ID" in report
        assert "P001" in report  # normal_execution 的患者ID

    def test_get_step_names(self, simple_pathway, normal_execution):
        """测试获取步骤名称"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        names = explainer._get_step_names(["S1", "S2"])
        assert "步骤1" in names
        assert "步骤2" in names

    def test_get_step_names_with_invalid_id(self, simple_pathway, normal_execution):
        """测试获取不存在步骤的名称"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        names = explainer._get_step_names(["S999"])
        assert "S999" in names  # 应该返回ID本身

    def test_get_step_execution(self, simple_pathway, normal_execution):
        """测试获取步骤执行记录"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        exec_ = explainer._get_step_execution("S1")
        assert exec_ is not None
        assert exec_.step_id == "S1"

    def test_get_step_execution_not_found(self, simple_pathway, normal_execution):
        """测试获取不存在的步骤执行记录"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        exec_ = explainer._get_step_execution("S999")
        assert exec_ is None

    def test_deviation_type_names(self, simple_pathway, normal_execution):
        """测试偏差类型名称映射"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        assert explainer.DEVIATION_TYPE_NAMES["mutex"] == "互斥违反"
        assert explainer.DEVIATION_TYPE_NAMES["temporal"] == "时限偏差"
        assert explainer.DEVIATION_TYPE_NAMES["sequential"] == "顺序偏差"
        assert explainer.DEVIATION_TYPE_NAMES["skip"] == "跳步"
        assert explainer.DEVIATION_TYPE_NAMES["incomplete"] == "未完成"
        assert explainer.DEVIATION_TYPE_NAMES["infeasibility"] == "逻辑冲突"

    def test_severity_levels(self, simple_pathway, normal_execution):
        """测试严重程度等级"""
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        assert explainer.SEVERITY_LEVELS[1] == "轻微"
        assert explainer.SEVERITY_LEVELS[3] == "较重"
        assert explainer.SEVERITY_LEVELS[5] == "危急"


class TestExplainResult:
    """测试 explain_result 函数"""

    def test_explain_result_function(self, simple_pathway, normal_execution):
        """测试便捷归因解释函数"""
        result = solve_pathway(simple_pathway, normal_execution)
        explanation = explain_result(simple_pathway, normal_execution, result)

        assert isinstance(explanation, str)
        assert len(explanation) > 0


class TestGetQuickSummary:
    """测试 get_quick_summary 函数"""

    def test_quick_summary_excellent(self):
        """测试优秀评分摘要"""
        result = SolveResult(
            patient_id="P001",
            feasible=True,
            score=95.0,
            violations=[],
            mcs=[],
            solving_time_ms=10.0,
        )

        summary = get_quick_summary(result)
        assert "优秀" in summary or "95" in summary

    def test_quick_summary_fail(self):
        """测试不合格评分摘要"""
        result = SolveResult(
            patient_id="P001",
            feasible=True,
            score=20.0,
            violations=[],
            mcs=[],
            solving_time_ms=10.0,
        )

        summary = get_quick_summary(result)
        assert "不合格" in summary or "20" in summary

    def test_quick_summary_with_violations(self):
        """测试有违反的摘要"""
        violations = [
            ConstraintViolation(
                constraint_type="mutex",
                source_step_id="S1",
                target_step_id="S2",
                violated_steps=["S1", "S2"],
                severity=4,
                description="Test",
                suggestion="Test",
            ),
        ]

        result = SolveResult(
            patient_id="P001",
            feasible=True,
            score=60.0,
            violations=violations,
            mcs=[],
            solving_time_ms=10.0,
        )

        summary = get_quick_summary(result)
        assert "偏差" in summary or "1" in summary

    def test_quick_summary_with_critical_violations(self):
        """测试有严重偏差的摘要"""
        violations = [
            ConstraintViolation(
                constraint_type="mutex",
                source_step_id="S1",
                target_step_id="S2",
                violated_steps=["S1", "S2"],
                severity=5,  # 危急
                description="Test",
                suggestion="Test",
            ),
        ]

        result = SolveResult(
            patient_id="P001",
            feasible=True,
            score=50.0,
            violations=violations,
            mcs=[],
            solving_time_ms=10.0,
        )

        summary = get_quick_summary(result)
        assert "严重" in summary or "偏差" in summary


class TestExplainerEdgeCases:
    """测试归因解释器边界情况"""

    def test_explain_with_no_violations(self, simple_pathway, normal_execution):
        """测试无违反的解释"""
        solver = solve_pathway(simple_pathway, normal_execution)
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        # 无违反时应该返回基础信息
        if solver.violations:
            explanation = explainer.explain_violation(solver.violations[0])
            assert isinstance(explanation, str)

    def test_explain_infeasibility_violation(self, simple_pathway):
        """测试逻辑冲突解释"""
        # 创建一个会导致逻辑冲突的场景
        violations = [
            ConstraintViolation(
                constraint_type="infeasibility",
                source_step_id="S1",
                target_step_id="S2",
                violated_steps=["S1", "S2"],
                severity=5,
                description="Test",
                suggestion="Test",
            ),
        ]

        result = SolveResult(
            patient_id="P001",
            feasible=False,
            score=0.0,
            violations=violations,
            mcs=[["S1", "S2"]],
            solving_time_ms=10.0,
        )

        explainer = ViolationExplainer(simple_pathway, simple_pathway)
        report = explainer.format_violation_report(result)

        assert "最小冲突集" in report or "冲突" in report

    def test_report_format_consistency(self, simple_pathway, normal_execution):
        """测试报告格式一致性"""
        solver = solve_pathway(simple_pathway, normal_execution)
        explainer = ViolationExplainer(simple_pathway, normal_execution)

        report1 = explainer.format_violation_report(solver)
        report2 = explainer.format_violation_report(solver)

        # 两次报告应该一致
        assert report1 == report2
