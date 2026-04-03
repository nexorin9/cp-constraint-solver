"""临床路径偏差约束求解器 - 患者分析详情页

显示单个患者的约束满足度评分、违反约束列表、归因说明、整改建议，
甘特图高亮偏差节点。
"""

import streamlit as st
from pathlib import Path

# 导入项目模块
from src.models import PathDefinition, PatientExecution, SolveResult, ConstraintViolation
from src.visualizers.gantt import draw_gantt_to_bytes
from src.explainer import ViolationExplainer, get_quick_summary


def get_violation_type_label(violation_type: str) -> str:
    """获取违反类型的中文标签"""
    labels = {
        "mutex": "互斥违反",
        "temporal": "时限偏差",
        "sequential": "顺序偏差",
        "skip": "跳步",
        "incomplete": "未完成",
        "infeasibility": "逻辑冲突",
    }
    return labels.get(violation_type, violation_type)


def get_severity_info(severity: int) -> tuple[str, str]:
    """获取严重程度的颜色和描述

    Returns:
        tuple: (emoji_icon, description)
    """
    if severity >= 5:
        return "🔴", "危急"
    elif severity >= 4:
        return "🔴", "严重"
    elif severity >= 3:
        return "🟠", "较重"
    elif severity >= 2:
        return "🟡", "一般"
    else:
        return "🟢", "轻微"


def render_page():
    """渲染患者分析详情页"""
    st.set_page_config(
        page_title="患者分析详情 - 临床路径偏差约束求解器",
        page_icon="🏥",
        layout="wide",
    )

    # 自定义样式
    st.markdown("""
    <style>
    .detail-header {
        font-size: 1.6rem;
        font-weight: bold;
        color: #1976D2;
        padding: 0.5rem 0;
    }
    .violation-card {
        background-color: #fff3e0;
        border-left: 4px solid #ff9800;
        padding: 1rem;
        margin: 0.5rem 0;
        border-radius: 4px;
    }
    .suggestion-card {
        background-color: #e8f5e9;
        border-left: 4px solid #4caf50;
        padding: 1rem;
        margin: 0.5rem 0;
        border-radius: 4px;
    }
    .severity-critical {
        color: #F44336;
        font-weight: bold;
    }
    .severity-high {
        color: #FF9800;
        font-weight: bold;
    }
    .severity-medium {
        color: #FFC107;
    }
    .severity-low {
        color: #4CAF50;
    }
    </style>
    """, unsafe_allow_html=True)

    # 页面标题
    st.markdown('<p class="detail-header">📋 患者分析详情</p>', unsafe_allow_html=True)

    # 检查是否有数据
    if 'pathway' not in st.session_state or 'execution' not in st.session_state or 'result' not in st.session_state:
        st.warning("⚠️ 请从主页选择一个患者进行分析")
        if st.button("← 返回主页"):
            st.switch_page("src/app.py")
        return

    pathway: PathDefinition = st.session_state.pathway
    execution: PatientExecution = st.session_state.execution
    result: SolveResult = st.session_state.result

    # 返回按钮
    if st.button("← 返回主页"):
        st.switch_page("src/app.py")

    st.markdown("---")

    # ========== 患者信息概览 ==========
    st.subheader("📌 患者信息")

    col_info1, col_info2, col_info3, col_info4 = st.columns(4)

    with col_info1:
        st.markdown(f"**患者ID：** {execution.patient_id}")

    with col_info2:
        st.markdown(f"**路径名称：** {pathway.name}")

    with col_info3:
        st.markdown(f"**路径版本：** {pathway.version}")

    with col_info4:
        if execution.start_time:
            st.markdown(f"**开始时间：** {execution.start_time.strftime('%Y-%m-%d %H:%M')}")

    st.markdown("---")

    # ========== 约束满足度评分 ==========
    st.subheader("📊 约束满足度评分")

    col_score1, col_score2, col_score3, col_score4 = st.columns(4)

    score = result.score
    with col_score1:
        if score >= 90:
            score_color = "🟢"
            score_label = "优秀"
        elif score >= 70:
            score_color = "🟡"
            score_label = "良好"
        elif score >= 50:
            score_color = "🟠"
            score_label = "一般"
        else:
            score_color = "🔴"
            score_label = "不合格"
        st.metric(
            label="综合得分",
            value=f"{score:.1f}",
            delta=score_label,
            help="约束满足度综合评分（0-100）"
        )

    with col_score2:
        deviation_count = result.get_deviation_count()
        st.metric(
            label="偏差数量",
            value=str(deviation_count),
            help="检测到的约束违反数量"
        )

    with col_score3:
        critical_count = len(result.get_critical_violations())
        st.metric(
            label="严重偏差",
            value=str(critical_count),
            help="严重程度≥4的偏差数量"
        )

    with col_score4:
        feasibility = "✅ 可行" if result.feasible else "❌ 不可行"
        st.metric(
            label="路径可行性",
            value=feasibility,
            help="路径在当前约束下是否可行"
        )

    # 快速摘要
    st.markdown("**快速摘要：**")
    summary = get_quick_summary(result)
    st.info(summary)

    st.markdown("---")

    # ========== 甘特图（高亮偏差节点） ==========
    st.subheader("📈 执行甘特图")

    try:
        gantt_bytes = draw_gantt_to_bytes(pathway, execution, result, figsize=(16, 8), dpi=100)
        st.image(gantt_bytes, use_container_width=True, caption="临床路径执行甘特图（红色高亮偏差节点）")
        st.caption("🟢 绿色=正常 | 🔴 红色=偏差/超时 | 灰色=跳过 | 背景=计划时间窗")
    except Exception as e:
        st.error(f"甘特图渲染失败：{str(e)}")

    st.markdown("---")

    # ========== 违反约束详情 ==========
    st.subheader("⚠️ 违反约束详情")

    if result.violations:
        # 按严重程度排序
        sorted_violations = sorted(result.violations, key=lambda v: v.severity, reverse=True)

        # 筛选选项
        col_filter1, col_filter2 = st.columns([3, 1])
        with col_filter1:
            filter_types = st.multiselect(
                "筛选约束类型",
                options=list(set(v.constraint_type for v in result.violations)),
                default=list(set(v.constraint_type for v in result.violations)),
                format_func=get_violation_type_label,
                key="violation_type_filter"
            )
        with col_filter2:
            filter_severity = st.selectbox(
                "严重程度",
                options=["全部", "≥4 严重", "≥3 较重", "≥2 一般"],
                index=0,
                key="severity_filter"
            )

        # 应用筛选
        filtered_violations = sorted_violations
        if filter_types:
            filtered_violations = [v for v in filtered_violations if v.constraint_type in filter_types]

        if filter_severity != "全部":
            min_severity = int(filter_severity.split("≥")[1].split(" ")[0])
            filtered_violations = [v for v in filtered_violations if v.severity >= min_severity]

        # 显示违反列表
        st.markdown(f"共 **{len(filtered_violations)}** 项违反（已按严重程度排序）")

        for i, violation in enumerate(filtered_violations, 1):
            severity_icon, severity_desc = get_severity_info(violation.severity)
            violation_type_label = get_violation_type_label(violation.constraint_type)

            # 获取步骤名称
            step_names = []
            for step_id in violation.violated_steps:
                step = pathway.get_step(step_id)
                if step:
                    step_names.append(step.name)

            with st.expander(f"{severity_icon} #{i} {violation_type_label}（{severity_desc}）", expanded=i <= 3):
                # 基础信息
                col_v1, col_v2 = st.columns([3, 1])
                with col_v1:
                    st.markdown(f"**违反描述：** {violation.description}")
                with col_v2:
                    severity_class = "severity-critical" if violation.severity >= 4 else "severity-high" if violation.severity >= 3 else "severity-medium"
                    st.markdown(f'<span class="{severity_class}">严重程度：{violation.severity}</span>', unsafe_allow_html=True)

                # 涉及步骤
                if step_names:
                    st.markdown(f"**涉及步骤：** {' → '.join(step_names)}")

                # 整改建议
                st.markdown(f"**整改建议：** {violation.suggestion}")

                # 详细归因说明
                explainer = ViolationExplainer(pathway, execution)
                detailed_explanation = explainer.explain_violation(violation)
                if detailed_explanation:
                    st.markdown("**详细归因：**")
                    st.text(detailed_explanation)
    else:
        st.success("🎉 未检测到约束违反！该路径执行完全符合临床路径规范。")

    st.markdown("---")

    # ========== 整改建议汇总 ==========
    st.subheader("📝 整改建议汇总")

    if result.violations:
        explainer = ViolationExplainer(pathway, execution)
        suggestions = explainer.generate_suggestions(result.violations)

        if suggestions:
            for i, suggestion in enumerate(suggestions, 1):
                st.markdown(f"""
                <div class="suggestion-card">
                    <strong>建议 {i}：</strong>{suggestion}
                </div>
                """, unsafe_allow_html=True)
        else:
            st.info("暂无具体整改建议")
    else:
        st.success("🎉 无需整改，路径执行完全符合规范！")

    st.markdown("---")

    # ========== 归因报告 ==========
    st.subheader("📄 归因报告")

    col_report1, col_report2 = st.columns(2)

    with col_report1:
        st.markdown("**快速报告：**")
        st.code(get_quick_summary(result), language=None)

    with col_report2:
        st.markdown("**详细报告：**")
        if pathway and execution:
            explainer = ViolationExplainer(pathway, execution)
            full_report = explainer.format_violation_report(result)
            st.text(full_report)

    # 导出报告按钮
    if st.button("📥 导出归因报告"):
        if pathway and execution:
            explainer = ViolationExplainer(pathway, execution)
            full_report = explainer.format_violation_report(result)
            # 生成下载文件
            report_filename = f"归因报告_{execution.patient_id}_{pathway.id}.txt"
            st.download_button(
                label="下载报告",
                data=full_report,
                file_name=report_filename,
                mime="text/plain"
            )

    st.markdown("---")

    # ========== 步骤执行明细 ==========
    st.subheader("📋 步骤执行明细")

    # 构建步骤数据
    step_data = []
    for step in pathway.steps:
        exec_record = None
        for se in execution.step_executions:
            if se.step_id == step.id:
                exec_record = se
                break

        if exec_record:
            status = "✅ 完成" if exec_record.completed else ("⏭️ 跳过" if exec_record.skipped else "❌ 未完成")
            is_deviated = exec_record.is_deviated()

            planned_start = exec_record.planned_start.strftime("%H:%M") if exec_record.planned_start else "-"
            planned_end = exec_record.planned_end.strftime("%H:%M") if exec_record.planned_end else "-"
            actual_start = exec_record.actual_start.strftime("%H:%M") if exec_record.actual_start else "-"
            actual_end = exec_record.actual_end.strftime("%H:%M") if exec_record.actual_end else "-"

            deviation_flag = "⚠️ 偏差" if is_deviated else ""
        else:
            status = "❌ 缺失"
            planned_start = planned_end = actual_start = actual_end = "-"
            deviation_flag = "⚠️ 无记录"

        step_data.append({
            "步骤": step.name,
            "状态": status,
            "计划开始": planned_start,
            "计划结束": planned_end,
            "实际开始": actual_start,
            "实际结束": actual_end,
            "偏差": deviation_flag
        })

    # 显示表格
    import pandas as pd
    df = pd.DataFrame(step_data)
    st.dataframe(df, use_container_width=True, hide_index=True)

    # 底部间距
    st.markdown("")


if __name__ == "__main__":
    render_page()
