"""临床路径偏差约束求解器 - 批量患者对比页面

表格展示所有患者的约束满足度得分，
支持排序和筛选，高亮低分患者，显示偏差类型分布柱状图。
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime
from typing import Optional

# 导入项目模块
from src.models import PathDefinition, PatientExecution, SolveResult, ConstraintViolation
from src.explainer import get_quick_summary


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


def get_score_color(score: float) -> str:
    """获取分数对应的颜色"""
    if score >= 90:
        return "🟢"
    elif score >= 70:
        return "🟡"
    elif score >= 50:
        return "🟠"
    else:
        return "🔴"


def get_score_label(score: float) -> str:
    """获取分数对应的评价标签"""
    if score >= 90:
        return "优秀"
    elif score >= 70:
        return "良好"
    elif score >= 50:
        return "一般"
    else:
        return "不合格"


def render_page():
    """渲染批量对比页面"""
    st.set_page_config(
        page_title="批量患者对比 - 临床路径偏差约束求解器",
        page_icon="🏥",
        layout="wide",
    )

    # 自定义样式
    st.markdown("""
    <style>
    .batch-header {
        font-size: 1.6rem;
        font-weight: bold;
        color: #1976D2;
        padding: 0.5rem 0;
    }
    .low-score-row {
        background-color: #ffebee !important;
    }
    .medium-score-row {
        background-color: #fff3e0 !important;
    }
    .high-score-row {
        background-color: #e8f5e9 !important;
    }
    .metric-card {
        background-color: #f5f5f5;
        border-radius: 8px;
        padding: 1rem;
        text-align: center;
    }
    </style>
    """, unsafe_allow_html=True)

    # 页面标题
    st.markdown('<p class="batch-header">📊 批量患者对比分析</p>', unsafe_allow_html=True)

    # 检查是否有批量数据
    if 'batch_results' not in st.session_state or not st.session_state.batch_results:
        st.warning("⚠️ 暂无批量分析数据。请从主页进行批量分析后再查看对比页面。")
        if st.button("← 返回主页"):
            st.switch_page("src/app.py")
        return

    # 获取批量数据
    batch_results = st.session_state.batch_results  # List of dicts with patient_id, execution, result
    pathway: PathDefinition = st.session_state.get('batch_pathway')

    # 返回按钮
    if st.button("← 返回主页"):
        st.switch_page("src/app.py")

    st.markdown("---")

    # ========== 汇总指标卡片 ==========
    st.subheader("📈 批量分析汇总")

    # 计算汇总统计
    total_patients = len(batch_results)
    scores = [r['result'].score for r in batch_results]
    avg_score = sum(scores) / len(scores) if scores else 0
    min_score = min(scores) if scores else 0
    max_score = max(scores) if scores else 0
    total_deviations = sum(r['result'].get_deviation_count() for r in batch_results)
    critical_count = sum(len(r['result'].get_critical_violations()) for r in batch_results)

    # 低分患者数量
    low_score_patients = [r for r in batch_results if r['result'].score < 70]
    low_score_count = len(low_score_patients)

    col_summary1, col_summary2, col_summary3, col_summary4, col_summary5 = st.columns(5)

    with col_summary1:
        st.metric(
            label="患者总数",
            value=str(total_patients),
            help="参与批量分析的患者数量"
        )

    with col_summary2:
        st.metric(
            label="平均得分",
            value=f"{avg_score:.1f}",
            delta=get_score_label(avg_score),
            help="所有患者的平均约束满足度得分"
        )

    with col_summary3:
        st.metric(
            label="最低分 / 最高分",
            value=f"{min_score:.0f} / {max_score:.0f}",
            help="得分范围"
        )

    with col_summary4:
        st.metric(
            label="偏差总数",
            value=str(total_deviations),
            help="所有患者检测到的偏差总数"
        )

    with col_summary5:
        delta_color = "off" if low_score_count == 0 else "inverse"
        st.metric(
            label="低分患者(<70)",
            value=str(low_score_count),
            help="得分低于70分的患者数量"
        )

    st.markdown("---")

    # ========== 偏差类型分布柱状图 ==========
    st.subheader("📊 偏差类型分布")

    # 统计各类型偏差数量
    deviation_type_counts = {}
    for r in batch_results:
        for v in r['result'].violations:
            vtype = v.constraint_type
            deviation_type_counts[vtype] = deviation_type_counts.get(vtype, 0) + 1

    if deviation_type_counts:
        # 创建柱状图
        col_chart1, col_chart2 = st.columns([2, 1])

        with col_chart1:
            # 偏差类型分布柱状图
            df_deviation = pd.DataFrame([
                {'偏差类型': get_violation_type_label(k), '数量': v}
                for k, v in deviation_type_counts.items()
            ])
            df_deviation = df_deviation.sort_values('数量', ascending=False)

            fig_bar = px.bar(
                df_deviation,
                x='偏差类型',
                y='数量',
                color='数量',
                color_continuous_scale='RdYlGn_r',
                title="各类型偏差数量分布"
            )
            fig_bar.update_layout(
                showlegend=False,
                xaxis_title="偏差类型",
                yaxis_title="出现次数",
                height=400
            )
            st.plotly_chart(fig_bar, use_container_width=True)

        with col_chart2:
            # 偏差类型饼图
            fig_pie = px.pie(
                df_deviation,
                values='数量',
                names='偏差类型',
                title="偏差类型占比",
                hole=0.4
            )
            fig_pie.update_layout(height=400)
            st.plotly_chart(fig_pie, use_container_width=True)
    else:
        st.info("🎉 所有患者均无偏差记录！")

    st.markdown("---")

    # ========== 患者得分分布直方图 ==========
    st.subheader("📈 患者得分分布")

    fig_hist = px.histogram(
        x=scores,
        nbins=10,
        title="患者得分分布直方图",
        labels={'x': '约束满足度得分', 'y': '患者数量'}
    )
    fig_hist.update_layout(
        showlegend=False,
        height=300
    )
    fig_hist.update_traces(marker_color='steelblue')
    st.plotly_chart(fig_hist, use_container_width=True)

    st.markdown("---")

    # ========== 患者表格（排序和筛选） ==========
    st.subheader("👥 患者明细表格")

    # 构建表格数据
    table_data = []
    for r in batch_results:
        execution: PatientExecution = r['execution']
        result: SolveResult = r['result']

        # 统计各类型偏差数量
        vtype_counts = {}
        for v in result.violations:
            vtype_counts[v.constraint_type] = vtype_counts.get(v.constraint_type, 0) + 1

        vtype_str = ", ".join([f"{get_violation_type_label(k)}:{v}" for k, v in vtype_counts.items()])

        table_data.append({
            "患者ID": execution.patient_id,
            "路径名称": pathway.name if pathway else execution.pathway_id,
            "综合得分": result.score,
            "偏差数量": result.get_deviation_count(),
            "严重偏差": len(result.get_critical_violations()),
            "可行性": "✅ 可行" if result.feasible else "❌ 不可行",
            "偏差类型": vtype_str if vtype_str else "无",
            "执行时间": execution.start_time.strftime("%Y-%m-%d %H:%M") if execution.start_time else "-",
        })

    df_patients = pd.DataFrame(table_data)

    # ========== 筛选控件 ==========
    col_filter1, col_filter2, col_filter3 = st.columns([2, 2, 2])

    with col_filter1:
        # 得分范围筛选
        score_range = st.slider(
            "得分范围",
            min_value=0,
            max_value=100,
            value=(0, 100),
            step=5,
            help="筛选得分范围内的患者"
        )

    with col_filter2:
        # 偏差类型筛选
        all_violation_types = list(set(deviation_type_counts.keys())) if deviation_type_counts else []
        if all_violation_types:
            selected_types = st.multiselect(
                "偏差类型",
                options=all_violation_types,
                default=all_violation_types,
                format_func=get_violation_type_label,
                help="筛选特定偏差类型的患者"
            )
        else:
            selected_types = []
            st.info("无偏差类型可筛选")

    with col_filter3:
        # 排序选项
        sort_options = st.selectbox(
            "排序方式",
            options=["综合得分(升序)", "综合得分(降序)", "偏差数量(升序)", "偏差数量(降序)", "患者ID"],
            help="选择排序方式"
        )

    # 应用筛选
    filtered_df = df_patients[
        (df_patients['综合得分'] >= score_range[0]) &
        (df_patients['综合得分'] <= score_range[1])
    ]

    # 应用偏差类型筛选
    if selected_types:
        # 筛选包含任一选中类型的患者
        mask = pd.Series([False] * len(filtered_df), index=filtered_df.index)
        for idx, row in filtered_df.iterrows():
            row_types = set(all_violation_types)
            if any(vtype in row['偏差类型'] for vtype in selected_types):
                mask[idx] = True
        filtered_df = filtered_df[mask]

    # 应用排序
    if sort_options == "综合得分(升序)":
        filtered_df = filtered_df.sort_values('综合得分', ascending=True)
    elif sort_options == "综合得分(降序)":
        filtered_df = filtered_df.sort_values('综合得分', ascending=False)
    elif sort_options == "偏差数量(升序)":
        filtered_df = filtered_df.sort_values('偏差数量', ascending=True)
    elif sort_options == "偏差数量(降序)":
        filtered_df = filtered_df.sort_values('偏差数量', ascending=False)
    else:
        filtered_df = filtered_df.sort_values('患者ID', ascending=True)

    # ========== 显示患者列表 ==========
    st.markdown(f"共筛选出 **{len(filtered_df)}** 名患者")

    # 高亮函数
    def highlight_score(row):
        score = row['综合得分']
        if score < 50:
            return ['background-color: #ffcdd2'] * len(row)
        elif score < 70:
            return ['background-color: #fff3e0'] * len(row)
        elif score >= 90:
            return ['background-color: #c8e6c9'] * len(row)
        return [''] * len(row)

    # 使用 Streamlit DataFrame 显示（支持排序）
    # 由于 Streamlit 的 data_editor 支持排序，我们使用它
    display_df = filtered_df.copy()
    display_df['综合得分'] = display_df['综合得分'].apply(lambda x: f"{x:.1f}")

    # 创建可编辑的 dataframe（用于排序显示）
    edited_df = st.dataframe(
        display_df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "患者ID": st.column_config.TextColumn("患者ID", width="medium"),
            "路径名称": st.column_config.TextColumn("路径名称", width="medium"),
            "综合得分": st.column_config.NumberColumn(
                "综合得分",
                width="small",
                format="%.1f"
            ),
            "偏差数量": st.column_config.NumberColumn("偏差数量", width="small"),
            "严重偏差": st.column_config.NumberColumn("严重偏差", width="small"),
            "可行性": st.column_config.TextColumn("可行性", width="small"),
            "偏差类型": st.column_config.TextColumn("偏差类型", width="large"),
            "执行时间": st.column_config.TextColumn("执行时间", width="medium"),
        }
    )

    # ========== 低分患者详情 ==========
    if low_score_patients:
        st.markdown("---")
        st.subheader("⚠️ 低分患者详情（<70分）")

        for r in low_score_patients[:5]:  # 最多显示5个
            execution: PatientExecution = r['execution']
            result: SolveResult = r['result']

            with st.expander(
                f"{get_score_color(result.score)} 患者 {execution.patient_id} "
                f"(得分: {result.score:.1f}, 偏差: {result.get_deviation_count()}个)"
            ):
                col_detail1, col_detail2 = st.columns([3, 1])

                with col_detail1:
                    st.markdown(f"**路径：** {pathway.name if pathway else execution.pathway_id}")
                    st.markdown(f"**执行时间：** {execution.start_time.strftime('%Y-%m-%d %H:%M') if execution.start_time else '-'}")
                    st.markdown(f"**偏差详情：** {result.get_deviation_count()}个")

                    # 显示违规列表
                    if result.violations:
                        for v in result.violations[:3]:  # 最多显示3个
                            st.markdown(
                                f"- {get_violation_type_label(v.constraint_type)}: "
                                f"{v.description[:50]}..."
                            )

                with col_detail2:
                    st.metric("综合得分", f"{result.score:.1f}")
                    st.metric("严重偏差", str(len(result.get_critical_violations())))

                # 查看详情按钮
                if st.button(f"查看详情 →", key=f"detail_{execution.patient_id}"):
                    st.session_state.patient_detail_id = execution.patient_id
                    st.session_state.pathway = pathway
                    st.session_state.execution = execution
                    st.session_state.result = result
                    st.switch_page("src/app_pages/patient_detail.py")

    # ========== 导出功能 ==========
    st.markdown("---")

    col_export1, col_export2 = st.columns([1, 3])

    with col_export1:
        # 导出 CSV
        csv_data = filtered_df.to_csv(index=False).encode('utf-8')
        st.download_button(
            label="📥 导出 CSV",
            data=csv_data,
            file_name=f"batch_analysis_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
            mime="text/csv",
            help="导出当前筛选结果为 CSV 文件"
        )

    with col_export2:
        # 生成汇总报告
        if st.button("📄 生成汇总报告"):
            report = generate_batch_report(batch_results, filtered_df, pathway)
            st.text_area("汇总报告预览", value=report, height=200, disabled=True)

            # 导出报告
            report_bytes = report.encode('utf-8')
            st.download_button(
                label="📥 下载报告",
                data=report_bytes,
                file_name=f"batch_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
                mime="text/plain"
            )

    # 底部间距
    st.markdown("")


def generate_batch_report(batch_results: list, filtered_df: pd.DataFrame, pathway: Optional[PathDefinition]) -> str:
    """生成批量分析汇总报告"""

    total_patients = len(batch_results)
    scores = [r['result'].score for r in batch_results]
    avg_score = sum(scores) / len(scores) if scores else 0

    # 统计偏差类型
    deviation_type_counts = {}
    for r in batch_results:
        for v in r['result'].violations:
            vtype = v.constraint_type
            deviation_type_counts[vtype] = deviation_type_counts.get(vtype, 0) + 1

    report_lines = [
        "=" * 60,
        "临床路径约束满足度批量分析汇总报告",
        "=" * 60,
        "",
        f"生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"路径名称: {pathway.name if pathway else 'N/A'}",
        f"版本: {pathway.version if pathway else 'N/A'}",
        "",
        "-" * 60,
        "一、汇总统计",
        "-" * 60,
        f"患者总数: {total_patients}",
        f"平均得分: {avg_score:.2f}",
        f"最低分: {min(scores):.2f}",
        f"最高分: {max(scores):.2f}",
        f"总偏差数: {sum(r['result'].get_deviation_count() for r in batch_results)}",
        "",
        "-" * 60,
        "二、偏差类型分布",
        "-" * 60,
    ]

    for vtype, count in sorted(deviation_type_counts.items(), key=lambda x: -x[1]):
        report_lines.append(f"  {get_violation_type_label(vtype)}: {count}次")

    report_lines.extend([
        "",
        "-" * 60,
        "三、低分患者列表（<70分）",
        "-" * 60,
    ])

    low_score = [r for r in batch_results if r['result'].score < 70]
    if low_score:
        for r in low_score:
            execution = r['execution']
            result = r['result']
            report_lines.append(
                f"  患者 {execution.patient_id}: "
                f"得分 {result.score:.1f}, "
                f"偏差 {result.get_deviation_count()}个, "
                f"严重 {len(result.get_critical_violations())}个"
            )
    else:
        report_lines.append("  无低分患者")

    report_lines.extend([
        "",
        "-" * 60,
        "四、筛选后患者列表",
        "-" * 60,
    ])

    for _, row in filtered_df.iterrows():
        report_lines.append(
            f"  患者 {row['患者ID']}: "
            f"得分 {row['综合得分']}, "
            f"偏差 {row['偏差数量']}个, "
            f"类型: {row['偏差类型']}"
        )

    report_lines.append("")
    report_lines.append("=" * 60)
    report_lines.append("报告结束")
    report_lines.append("=" * 60)

    return "\n".join(report_lines)


if __name__ == "__main__":
    render_page()