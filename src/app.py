"""临床路径偏差约束求解器 - Streamlit Web 应用主页面

侧边栏：路径选择（上传YAML/选择预设路径）
主区域：甘特图和满足度雷达图
底部：偏差明细表格
"""

import io
from pathlib import Path

import streamlit as st

# 导入项目模块
from src.models import PathDefinition, PatientExecution, SolveResult
from src.config_loader import load_path_definition, load_patient_execution
from src.solver import solve_pathway
from src.simulator import generate_normal_execution, inject_timeout_deviation, inject_skip_deviation, inject_mutex_violation
from src.visualizers.gantt import draw_gantt_to_bytes
from src.visualizers.radar import draw_radar_to_bytes, draw_multi_patient_radar
from src.explainer import ViolationExplainer, get_quick_summary


# 预设路径定义
PRESET_PATHWAYS = {
    "急性阑尾炎临床路径（测试数据）": "data/test_pathway.yaml",
}

# 示例患者ID（用于演示）
DEMO_PATIENT_ID = "P0001"


def load_preset_pathway(path_key: str) -> PathDefinition:
    """加载预设路径"""
    file_path = PRESET_PATHWAYS.get(path_key)
    if file_path:
        # 相对于项目根目录
        project_root = Path(__file__).parent.parent
        full_path = project_root / file_path
        return load_path_definition(full_path)
    raise ValueError(f"未找到预设路径: {path_key}")


def generate_demo_execution(pathway: PathDefinition, deviation_type: str = "normal") -> PatientExecution:
    """生成演示用执行数据

    Args:
        pathway: 路径定义
        deviation_type: 偏差类型 ("normal", "timeout", "skip", "mutex")

    Returns:
        PatientExecution 对象
    """
    from datetime import datetime
    base_time = datetime(2024, 1, 15, 8, 0, 0)

    if deviation_type == "normal":
        execution = generate_normal_execution(pathway, DEMO_PATIENT_ID, base_time, time_jitter_min=5)
    elif deviation_type == "timeout":
        execution = generate_normal_execution(pathway, DEMO_PATIENT_ID, base_time, time_jitter_min=5)
        execution = inject_timeout_deviation(execution, pathway, deviation_min=120)
    elif deviation_type == "skip":
        execution = generate_normal_execution(pathway, DEMO_PATIENT_ID, base_time, time_jitter_min=5)
        execution = inject_skip_deviation(execution)
    elif deviation_type == "mutex":
        execution = generate_normal_execution(pathway, DEMO_PATIENT_ID, base_time, time_jitter_min=5)
        execution = inject_mutex_violation(execution, pathway)
    else:
        execution = generate_normal_execution(pathway, DEMO_PATIENT_ID, base_time, time_jitter_min=5)

    return execution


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


def get_severity_color(severity: int) -> str:
    """获取严重程度的颜色"""
    if severity >= 4:
        return "🔴"
    elif severity >= 3:
        return "🟠"
    elif severity >= 2:
        return "🟡"
    else:
        return "🟢"


def render_page():
    """渲染 Streamlit 主页面"""
    st.set_page_config(
        page_title="临床路径偏差约束求解器",
        page_icon="🏥",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    # 自定义样式
    st.markdown("""
    <style>
    .main-header {
        font-size: 1.8rem;
        font-weight: bold;
        color: #1976D2;
        padding: 0.5rem 0;
    }
    .metric-card {
        background-color: #f5f5f5;
        border-radius: 8px;
        padding: 1rem;
        text-align: center;
    }
    .deviation-high {
        color: #F44336;
        font-weight: bold;
    }
    .deviation-medium {
        color: #FF9800;
        font-weight: bold;
    }
    .deviation-low {
        color: #4CAF50;
    }
    </style>
    """, unsafe_allow_html=True)

    # 页面标题
    st.markdown('<p class="main-header">🏥 临床路径偏差约束求解器</p>', unsafe_allow_html=True)
    st.markdown("---")

    # ========== 侧边栏 ==========
    with st.sidebar:
        st.header("⚙️ 配置")

        # 路径选择方式
        pathway_source = st.radio(
            "路径来源",
            ["上传 YAML 文件", "选择预设路径"],
            help="选择路径定义文件的来源"
        )

        pathway = None
        if pathway_source == "上传 YAML 文件":
            uploaded_file = st.file_uploader(
                "上传路径定义 YAML",
                type=["yaml", "yml"],
                help="上传符合格式的临床路径定义文件"
            )
            if uploaded_file:
                try:
                    # 将上传的文件内容写入临时文件
                    content = uploaded_file.read()
                    import yaml
                    data = yaml.safe_load(content)
                    from src.config_loader import load_path_definition_from_dict
                    pathway = load_path_definition_from_dict(data)
                    st.success(f"✅ 已加载：{pathway.name}")
                except Exception as e:
                    st.error(f"❌ 加载失败：{str(e)}")
        else:
            # 选择预设路径
            selected_preset = st.selectbox(
                "选择预设路径",
                list(PRESET_PATHWAYS.keys()),
                help="选择已配置的临床路径"
            )
            if selected_preset:
                try:
                    pathway = load_preset_pathway(selected_preset)
                    st.success(f"✅ 已加载：{pathway.name}")
                except Exception as e:
                    st.error(f"❌ 加载失败：{str(e)}")

        st.divider()

        # 执行数据来源
        st.subheader("📊 执行数据")
        data_source = st.radio(
            "数据来源",
            ["生成演示数据", "上传执行记录 CSV"],
            horizontal=True,
            help="选择执行数据的来源"
        )

        execution = None
        deviation_type = "normal"

        if data_source == "生成演示数据":
            if pathway:
                deviation_type = st.selectbox(
                    "偏差类型",
                    ["normal", "timeout", "skip", "mutex"],
                    format_func=lambda x: {
                        "normal": "正常执行",
                        "timeout": "超时偏差",
                        "skip": "跳步偏差",
                        "mutex": "互斥违反",
                    }[x],
                    help="选择要演示的偏差类型"
                )
        else:
            uploaded_exec = st.file_uploader(
                "上传执行记录 CSV",
                type=["csv"],
                help="上传患者执行记录 CSV 文件"
            )
            if uploaded_exec and pathway:
                try:
                    # 写入临时文件
                    exec_path = Path("temp_exec.csv")
                    exec_path.write_bytes(uploaded_exec.read())
                    patients = load_patient_execution(exec_path)
                    if patients:
                        # 取第一个患者
                        execution = patients[0]
                        st.success(f"✅ 已加载患者：{execution.patient_id}")
                    exec_path.unlink(missing_ok=True)
                except Exception as e:
                    st.error(f"❌ 加载失败：{str(e)}")

        st.divider()

        # 求解器参数
        st.subheader("🔧 求解器参数")
        time_limit = st.slider(
            "时间限制（秒）",
            min_value=1,
            max_value=30,
            value=5,
            help="CP-SAT 求解器的时间限制"
        )

        analyze_button = st.button("🚀 开始分析", type="primary", use_container_width=True)

    # ========== 主区域 ==========
    if pathway and (analyze_button or (execution is not None)):
        # 生成或使用已有执行数据
        if execution is None:
            execution = generate_demo_execution(pathway, deviation_type)

        # 求解
        with st.spinner("正在求解约束满足度..."):
            result = solve_pathway(pathway, execution, time_limit_ms=time_limit * 1000)

        # 第一行：概览指标卡片
        st.subheader("📈 约束满足度概览")

        col1, col2, col3, col4 = st.columns(4)

        with col1:
            score = result.score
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

        with col2:
            deviation_count = result.get_deviation_count()
            st.metric(
                label="偏差数量",
                value=str(deviation_count),
                help="检测到的约束违反数量"
            )

        with col3:
            critical_count = len(result.get_critical_violations())
            st.metric(
                label="严重偏差",
                value=str(critical_count),
                help="严重程度≥4的偏差数量"
            )

        with col4:
            feasibility = "✅ 可行" if result.feasible else "❌ 不可行"
            st.metric(
                label="路径可行性",
                value=feasibility,
                help="路径在当前约束下是否可行"
            )

        st.markdown("---")

        # 第二行：可视化
        st.subheader("📊 可视化分析")

        tab_gantt, tab_radar = st.tabs(["📊 甘特图", "📡 雷达图"])

        with tab_gantt:
            try:
                gantt_bytes = draw_gantt_to_bytes(pathway, execution, result, figsize=(14, 8), dpi=100)
                st.image(gantt_bytes, use_container_width=True, caption="临床路径执行甘特图")
                st.caption("🟢 绿色=正常 | 🔴 红色=偏差/超时 | 灰色=跳过 | 背景=计划时间窗")
            except Exception as e:
                st.error(f"甘特图渲染失败：{str(e)}")

        with tab_radar:
            try:
                radar_bytes = draw_radar_to_bytes(pathway, execution, result, figsize=(8, 8), dpi=100)
                st.image(radar_bytes, use_container_width=True, caption="约束满足度雷达图")
                st.caption("从时限遵守、步骤完整、互斥规避、顺序正确四个维度评估")
            except Exception as e:
                st.error(f"雷达图渲染失败：{str(e)}")

        st.markdown("---")

        # 第三行：偏差明细
        st.subheader("📋 偏差明细")

        if result.violations:
            # 按严重程度排序
            sorted_violations = sorted(result.violations, key=lambda v: v.severity, reverse=True)

            # 偏差类型筛选
            col_filter1, col_filter2 = st.columns([3, 1])
            with col_filter1:
                filter_type = st.multiselect(
                    "筛选偏差类型",
                    options=list(set(v.constraint_type for v in result.violations)),
                    default=list(set(v.constraint_type for v in result.violations)),
                    format_func=get_violation_type_label,
                )
            with col_filter2:
                filter_severity = st.selectbox(
                    "严重程度",
                    options=["全部", "≥4 严重", "≥3 较重", "≥2 一般"],
                    index=0,
                )

            # 应用筛选
            filtered_violations = sorted_violations
            if filter_type:
                filtered_violations = [v for v in filtered_violations if v.constraint_type in filter_type]

            if filter_severity != "全部":
                min_severity = int(filter_severity.split("≥")[1].split(" ")[0])
                filtered_violations = [v for v in filtered_violations if v.severity >= min_severity]

            # 显示偏差列表
            for i, violation in enumerate(filtered_violations, 1):
                severity_icon = get_severity_color(violation.severity)
                violation_type_label = get_violation_type_label(violation.constraint_type)

                with st.expander(f"{severity_icon} #{i} {violation_type_label}（严重程度: {violation.severity}）", expanded=i <= 3):
                    st.markdown(f"**描述：** {violation.description}")
                    st.markdown(f"**整改建议：** {violation.suggestion}")

                    # 显示涉及的步骤
                    step_names = []
                    for step_id in violation.violated_steps:
                        step = pathway.get_step(step_id)
                        if step:
                            step_names.append(step.name)
                    if step_names:
                        st.markdown(f"**涉及步骤：** {' → '.join(step_names)}")
        else:
            st.success("🎉 未检测到约束违反！该路径执行完全符合临床路径规范。")

        st.markdown("---")

        # 第四行：快速摘要
        st.subheader("📝 分析摘要")

        col_sum1, col_sum2 = st.columns(2)
        with col_sum1:
            st.code(get_quick_summary(result), language=None)
        with col_sum2:
            if pathway and execution:
                explainer = ViolationExplainer(pathway, execution)
                summary_report = explainer.format_violation_report(result)
                st.text(summary_report)

    else:
        # 空状态
        st.info("👈 请在侧边栏选择路径定义文件或预设路径，然后点击「开始分析」")
        st.markdown("""
        ### 使用说明

        1. **选择路径**：上传 YAML 格式的路径定义文件，或选择预设路径
        2. **准备数据**：使用演示数据或上传实际执行记录 CSV
        3. **开始分析**：点击侧边栏的「开始分析」按钮
        4. **查看结果**：查看甘特图、雷达图和偏差明细

        ### 路径定义格式

        ```yaml
        id: pathway_001
        name: 急性阑尾炎临床路径
        version: "1.0"
        steps:
          - id: step1
            name: 入院评估
            duration_min: 60
        constraints:
          - type: temporal
            source_step_id: step1
            target_step_id: step2
            min_gap: 30
        ```
        """)


if __name__ == "__main__":
    render_page()
