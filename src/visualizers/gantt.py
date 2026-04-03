"""甘特图可视化模块 - 显示路径执行时间线和约束违反"""

import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import matplotlib.dates as mdates
from datetime import datetime, timedelta
from typing import Optional
import io

from src.models import (
    PathDefinition,
    PatientExecution,
    StepExecution,
    SolveResult,
    ConstraintViolation,
)


# 颜色定义
COLOR_NORMAL = '#4CAF50'      # 绿色 - 正常
COLOR_DEVIATION = '#F44336'  # 红色 - 偏差
COLOR_SKIPPED = '#9E9E9E'    # 灰色 - 跳过
COLOR_PLANNED = '#E0E0E0'    # 浅灰色 - 计划时间窗
COLOR_MUTEX_ARROW = '#FF5722'  # 橙红色 - 互斥关系箭头
COLOR_TEMPORAL_ARROW = '#2196F3'  # 蓝色 - 时限约束箭头


def _get_step_color(execution: StepExecution) -> str:
    """根据执行状态返回颜色"""
    if execution.skipped:
        return COLOR_SKIPPED
    if execution.is_deviated():
        return COLOR_DEVIATION
    return COLOR_NORMAL


def _get_deviation_label(execution: StepExecution) -> str:
    """获取偏差类型标签"""
    if execution.skipped:
        return " (跳过)"
    deviation_type = execution.get_deviation_type()
    if deviation_type != "正常":
        return f" ({deviation_type})"
    return ""


def draw_gantt(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    figsize: tuple = (14, 8),
    title: Optional[str] = None,
) -> plt.Figure:
    """绘制甘特图

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果
        figsize: 图表大小 (宽, 高)
        title: 图表标题

    Returns:
        matplotlib Figure 对象
    """
    if title is None:
        title = f"临床路径执行甘特图 - 患者 {execution.patient_id}"

    # 创建图表
    fig, ax = plt.subplots(figsize=figsize)

    # 收集所有时间点用于 x 轴设置
    all_times = []

    # 按步骤顺序排序
    steps_sorted = sorted(pathway.steps, key=lambda s: s.max_start_offset or 0)

    # 绘制每个步骤
    y_labels = []
    y_positions = []
    bar_height = 0.6

    for idx, step in enumerate(steps_sorted):
        y_pos = idx
        y_labels.append(f"{step.name}")
        y_positions.append(y_pos)

        # 查找对应的执行记录
        exec_record = None
        for se in execution.step_executions:
            if se.step_id == step.id:
                exec_record = se
                break

        # 计算计划时间窗
        if execution.start_time and step.max_start_offset is not None:
            planned_start = execution.start_time
            planned_end = planned_start + timedelta(minutes=step.duration_min)
            # 允许开始时间有弹性
            window_start = planned_start - timedelta(minutes=30)
            window_end = planned_end + timedelta(minutes=30)
            all_times.extend([window_start, window_end])

        # 绘制计划时间窗（灰色背景）
        if exec_record and execution.start_time:
            window_start = planned_start - timedelta(minutes=30)
            window_end = planned_end + timedelta(minutes=30)
            ax.barh(
                y_pos,
                mdates.date2num(window_end) - mdates.date2num(window_start),
                left=mdates.date2num(window_start),
                height=bar_height,
                color=COLOR_PLANNED,
                alpha=0.5,
                hatch='///',
                edgecolor='#BDBDBD',
                linewidth=0.5,
            )

        # 绘制实际执行时间
        if exec_record and exec_record.actual_start and exec_record.actual_end:
            color = _get_step_color(exec_record)
            width = mdates.date2num(exec_record.actual_end) - mdates.date2num(exec_record.actual_start)
            left = mdates.date2num(exec_record.actual_start)

            bar = ax.barh(
                y_pos,
                width,
                left=left,
                height=bar_height,
                color=color,
                edgecolor='white',
                linewidth=1,
            )

            # 添加标签
            deviation_label = _get_deviation_label(exec_record)
            ax.text(
                left + width / 2,
                y_pos,
                f"{exec_record.actual_start.strftime('%H:%M')}-{exec_record.actual_end.strftime('%H:%M')}{deviation_label}",
                ha='center',
                va='center',
                fontsize=8,
                color='white',
                fontweight='bold',
            )

            all_times.extend([exec_record.actual_start, exec_record.actual_end])
        elif exec_record and exec_record.skipped:
            # 绘制跳过标记
            ax.text(
                0.5,
                y_pos,
                "已跳过",
                ha='center',
                va='center',
                fontsize=9,
                color=COLOR_SKIPPED,
                fontweight='bold',
                transform=ax.get_yaxis_transform(),
            )

    # 绘制互斥关系箭头
    for step in pathway.steps:
        for mutex_id in step.mutex_with:
            if mutex_id in pathway.get_step_ids():
                # 找到互斥步骤的位置
                source_idx = next((i for i, s in enumerate(steps_sorted) if s.id == step.id), None)
                target_idx = next((i for i, s in enumerate(steps_sorted) if s.id == mutex_id), None)
                if source_idx is not None and target_idx is not None:
                    # 检查是否有互斥违反
                    is_violated = any(
                        v.constraint_type == 'mutex' and
                        mutex_id in v.violated_steps and
                        step.id in v.violated_steps
                        for v in result.violations
                    )
                    arrow_color = COLOR_MUTEX_ARROW if is_violated else '#BDBDBD'
                    style = '->,head_width=0.3,head_length=0.2' if is_violated else '-'

                    # 绘制弯曲线条表示互斥关系
                    ax.annotate(
                        '',
                        xy=(0.98, target_idx),
                        xytext=(0.98, source_idx),
                        xycoords=('axes fraction', 'data'),
                        textcoords=('axes fraction', 'data'),
                        arrowprops=dict(
                            arrowstyle=style,
                            color=arrow_color,
                            lw=1.5 if is_violated else 0.8,
                            connectionstyle='arc3,rad=0.1',
                        ),
                    )
                    # 添加互斥标签
                    ax.text(
                        1.01,
                        (source_idx + target_idx) / 2,
                        '互斥',
                        ha='left',
                        va='center',
                        fontsize=7,
                        color=arrow_color,
                        transform=ax.get_yaxis_transform(),
                    )

    # 绘制时限约束箭头
    for constraint in pathway.constraints:
        if constraint.type == 'temporal' and constraint.target_step_id:
            source_idx = next((i for i, s in enumerate(steps_sorted) if s.id == constraint.source_step_id), None)
            target_idx = next((i for i, s in enumerate(steps_sorted) if s.id == constraint.target_step_id), None)
            if source_idx is not None and target_idx is not None:
                # 检查是否违反
                is_violated = any(
                    v.constraint_type == 'temporal' and
                    constraint.target_step_id in v.violated_steps
                    for v in result.violations
                )
                arrow_color = COLOR_TEMPORAL_ARROW if is_violated else '#BDBDBD'
                style = '->,head_width=0.3,head_length=0.2' if is_violated else '-'

                ax.annotate(
                    '',
                    xy=(0.94, target_idx),
                    xytext=(0.94, source_idx),
                    xycoords=('axes fraction', 'data'),
                    textcoords=('axes fraction', 'data'),
                    arrowprops=dict(
                        arrowstyle=style,
                        color=arrow_color,
                        lw=1.5 if is_violated else 0.8,
                        connectionstyle='arc3,rad=-0.1',
                    ),
                )
                if constraint.min_gap:
                    ax.text(
                        0.92,
                        (source_idx + target_idx) / 2,
                        f'{constraint.min_gap}min',
                        ha='right',
                        va='center',
                        fontsize=6,
                        color=arrow_color,
                        transform=ax.get_yaxis_transform(),
                    )

    # 设置 Y 轴
    ax.set_yticks(y_positions)
    ax.set_yticklabels(y_labels)
    ax.set_ylim(-0.5, len(steps_sorted) - 0.5)

    # 设置 X 轴为时间格式
    if all_times:
        ax.xaxis.set_major_formatter(mdates.DateFormatter('%H:%M'))
        ax.xaxis.set_major_locator(mdates.MinuteLocator(interval=60))
        # 设置 x 轴范围
        min_time = min(all_times)
        max_time = max(all_times)
        ax.set_xlim(
            mdates.date2num(min_time - timedelta(minutes=30)),
            mdates.date2num(max_time + timedelta(minutes=30)),
        )
        plt.setp(ax.xaxis.get_majorticklabels(), rotation=45, ha='right')

    # 设置标题和标签
    ax.set_title(title, fontsize=12, fontweight='bold', pad=10)
    ax.set_xlabel('时间', fontsize=10)
    ax.set_ylabel('步骤', fontsize=10)

    # 添加图例
    legend_elements = [
        mpatches.Patch(color=COLOR_NORMAL, label='正常'),
        mpatches.Patch(color=COLOR_DEVIATION, label='偏差/超时'),
        mpatches.Patch(color=COLOR_SKIPPED, label='跳过'),
        mpatches.Patch(facecolor=COLOR_PLANNED, alpha=0.5, hatch='///', label='计划时间窗'),
    ]
    ax.legend(
        handles=legend_elements,
        loc='upper right',
        fontsize=8,
        framealpha=0.9,
    )

    # 添加得分信息
    score_text = f"约束满足度: {result.score:.1f}分"
    if result.violations:
        score_text += f" | 违反: {len(result.violations)}项"
    ax.text(
        0.02,
        0.02,
        score_text,
        transform=ax.transAxes,
        fontsize=9,
        verticalalignment='bottom',
        bbox=dict(boxstyle='round', facecolor='wheat', alpha=0.8),
    )

    # 调整布局
    plt.tight_layout()

    return fig


def draw_gantt_to_file(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    output_path: str,
    figsize: tuple = (14, 8),
    dpi: int = 150,
) -> None:
    """绘制甘特图并保存到文件

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果
        output_path: 输出文件路径
        figsize: 图表大小 (宽, 高)
        dpi: 图片分辨率
    """
    fig = draw_gantt(pathway, execution, result, figsize)
    fig.savefig(
        output_path,
        dpi=dpi,
        bbox_inches='tight',
        facecolor='white',
        edgecolor='none',
    )
    plt.close(fig)


def draw_gantt_to_bytes(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    figsize: tuple = (14, 8),
    dpi: int = 100,
) -> bytes:
    """绘制甘特图并返回字节数据

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果
        figsize: 图表大小 (宽, 高)
        dpi: 图片分辨率

    Returns:
        PNG 格式的字节数据
    """
    fig = draw_gantt(pathway, execution, result, figsize)
    buf = io.BytesIO()
    fig.savefig(
        buf,
        format='png',
        dpi=dpi,
        bbox_inches='tight',
        facecolor='white',
        edgecolor='none',
    )
    plt.close(fig)
    buf.seek(0)
    return buf.getvalue()
