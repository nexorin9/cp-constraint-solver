"""单元测试：csp_builder 模块"""

from datetime import datetime, timedelta

from src.csp_builder import CSPBuilder, build_csp_model
from src.models import PathStep, PathConstraint, PathDefinition, StepExecution, PatientExecution


class TestCSPBuilder:
    """测试 CSPBuilder 类"""

    def test_build_variables(self, simple_pathway, normal_execution):
        """测试变量构建"""
        builder = CSPBuilder(simple_pathway, normal_execution)

        # 检查步骤完成变量
        assert "S1" in builder.step_done
        assert "S2" in builder.step_done
        assert "S3" in builder.step_done

        # 检查时间变量
        assert "S1" in builder.step_start
        assert "S1" in builder.step_end

    def test_build_mutex_constraints(self, pathway_with_mutex, mutex_violation_execution):
        """测试互斥约束构建"""
        builder = CSPBuilder(pathway_with_mutex, mutex_violation_execution)

        # 检查互斥约束是否被添加
        mutex_constraints = [c for c in builder.added_constraints if "mutex" in c]
        assert len(mutex_constraints) > 0

    def test_build_temporal_constraints(self, pathway_with_temporal, temporal_violation_execution):
        """测试时限约束构建"""
        builder = CSPBuilder(pathway_with_temporal, temporal_violation_execution)

        # 检查时限约束是否被添加
        temporal_constraints = [c for c in builder.added_constraints if "temporal" in c]
        assert len(temporal_constraints) >= 2  # 至少两个时限约束

    def test_build_sequential_constraints(self, pathway_with_sequential, skip_violation_execution):
        """测试顺序约束构建"""
        builder = CSPBuilder(pathway_with_sequential, skip_violation_execution)

        # 检查顺序约束是否被添加
        seq_constraints = [c for c in builder.added_constraints if "sequential" in c]
        assert len(seq_constraints) >= 2  # S1->S2, S2->S3

    def test_get_model(self, simple_pathway, normal_execution):
        """测试获取构建好的模型"""
        builder = CSPBuilder(simple_pathway, normal_execution)
        model = builder.get_model()

        assert model is not None

    def test_get_step_variables(self, simple_pathway, normal_execution):
        """测试获取步骤变量"""
        builder = CSPBuilder(simple_pathway, normal_execution)

        done_var = builder.get_step_done_var("S1")
        assert done_var is not None

        start_var = builder.get_step_start_var("S1")
        assert start_var is not None

        end_var = builder.get_step_end_var("S1")
        assert end_var is not None

    def test_get_nonexistent_step_variable(self, simple_pathway, normal_execution):
        """测试获取不存在的步骤变量"""
        builder = CSPBuilder(simple_pathway, normal_execution)

        done_var = builder.get_step_done_var("S999")
        assert done_var is None

    def test_get_all_variables(self, simple_pathway, normal_execution):
        """测试获取所有变量"""
        builder = CSPBuilder(simple_pathway, normal_execution)

        all_vars = builder.get_all_variables()
        assert "step_done" in all_vars
        assert "step_start" in all_vars
        assert "step_end" in all_vars

    def test_get_added_constraints(self, pathway_with_mutex, mutex_violation_execution):
        """测试获取已添加的约束列表"""
        builder = CSPBuilder(pathway_with_mutex, mutex_violation_execution)

        constraints = builder.get_added_constraints()
        assert isinstance(constraints, list)
        assert len(constraints) > 0

    def test_apply_actual_execution_completed(self, simple_pathway):
        """测试应用已完成的执行记录"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="test",
            step_executions=[
                StepExecution(
                    step_id="S1",
                    actual_start=base_time,
                    actual_end=base_time + timedelta(minutes=30),
                    completed=True,
                    skipped=False,
                ),
            ],
            start_time=base_time,
        )

        builder = CSPBuilder(simple_pathway, execution)

        # 验证变量已创建
        assert "S1" in builder.step_done


class TestBuildCSPModel:
    """测试 build_csp_model 便捷函数"""

    def test_build_csp_model_function(self, simple_pathway, normal_execution):
        """测试便捷函数"""
        builder = build_csp_model(simple_pathway, normal_execution)

        assert isinstance(builder, CSPBuilder)
        assert builder.pathway == simple_pathway
        assert builder.execution == normal_execution


class TestCSPBuilderEdgeCases:
    """测试 CSPBuilder 边界情况"""

    def test_empty_pathway(self):
        """测试空路径"""
        pathway = PathDefinition(
            id="empty",
            name="空路径",
            steps=[],
        )
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="empty",
            step_executions=[],
        )

        builder = CSPBuilder(pathway, execution)
        assert len(builder.step_done) == 0

    def test_execution_with_skipped_steps(self, pathway_with_sequential):
        """测试包含跳步骤的执行记录"""
        base_time = datetime(2024, 1, 1, 8, 0, 0)
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="test",
            step_executions=[
                StepExecution(
                    step_id="S1",
                    actual_start=base_time,
                    actual_end=base_time + timedelta(minutes=30),
                    completed=True,
                    skipped=False,
                ),
                StepExecution(
                    step_id="S2",
                    completed=False,
                    skipped=True,  # 跳过S2
                ),
                StepExecution(
                    step_id="S3",
                    actual_start=base_time + timedelta(minutes=30),
                    actual_end=base_time + timedelta(minutes=150),
                    completed=True,
                    skipped=False,
                ),
            ],
            start_time=base_time,
        )

        builder = CSPBuilder(pathway_with_sequential, execution)
        assert "S1" in builder.step_done
        assert "S2" in builder.step_done
        assert "S3" in builder.step_done

    def test_execution_with_no_start_time(self, simple_pathway):
        """测试没有开始时间的执行记录"""
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="test",
            step_executions=[
                StepExecution(
                    step_id="S1",
                    completed=True,
                    skipped=False,
                ),
            ],
            start_time=None,  # 无开始时间
        )

        builder = CSPBuilder(simple_pathway, execution)
        assert "S1" in builder.step_done

    def test_steps_with_mutex_self_reference(self):
        """测试自引用的互斥约束（应被忽略）"""
        steps = [
            PathStep(id="S1", name="步骤1", duration_min=30, mutex_with=["S1"]),
        ]
        pathway = PathDefinition(
            id="test",
            name="测试",
            steps=steps,
        )
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="test",
            step_executions=[
                StepExecution(step_id="S1", completed=True),
            ],
        )

        # 不应抛出异常
        builder = CSPBuilder(pathway, execution)
        assert "S1" in builder.step_done

    def test_constraint_referencing_nonexistent_step(self):
        """测试约束引用不存在的步骤"""
        steps = [
            PathStep(id="S1", name="步骤1", duration_min=30),
        ]
        constraints = [
            PathConstraint(type="temporal", source_step_id="S1", target_step_id="S999"),
        ]
        pathway = PathDefinition(
            id="test",
            name="测试",
            steps=steps,
            constraints=constraints,
        )
        execution = PatientExecution(
            patient_id="P001",
            pathway_id="test",
            step_executions=[
                StepExecution(step_id="S1", completed=True),
            ],
        )

        # 应该能创建builder，但约束会被跳过
        builder = CSPBuilder(pathway, execution)
        assert builder is not None
