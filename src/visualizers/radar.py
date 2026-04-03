"""雷达图可视化模块 - 多维度约束满足度"""

import io
from typing import Optional

import matplotlib.pyplot as plt
import matplotlib
import numpy as np

from src.models import PathDefinition, PatientExecution, SolveResult, ConstraintViolation

# 中文字体支持
matplotlib.rcParams['font.sans-serif'] = ['SimHei', 'Microsoft YaHei', 'WenQuanYi Micro Hei', 'DejaVu Sans']
matplotlib.rcParams['axes.unicode_minus'] = False

# 维度定义
DIMENSION_LABELS = ['时限遵守', '步骤完整', '互斥规避', '顺序正确']
DIMENSION_KEYS = ['temporal', 'completeness', 'mutex', 'sequential']

# 颜色配置
COLOR_FILL = '#2196F3'
COLOR_LINE = '#1565C0'
COLOR_GRID = '#E0E0E0'
COLOR_TEXT = '#424242'

# 多患者对比颜色
PATIENT_COLORS = [
    '#4CAF50', '#F44336', '#2196F3', '#FF9800',
    '#9C27B0', '#00BCD4', '#FF5722', '#795548',
]


def _calculate_dimension_scores(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
) -> dict[str, float]:
    """计算各维度得分

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果

    Returns:
        dict: 各维度得分 {维度名: 得分 0-100}
    """
    total_steps = len(pathway.steps)
    if total_steps == 0:
        return {k: 100.0 for k in DIMENSION_KEYS}

    # 按时间统计违反数
    temporal_violations = [v for v in result.violations if v.constraint_type == 'temporal']
    mutex_violations = [v for v in result.violations if v.constraint_type == 'mutex']
    sequential_violations = [v for v in result.violations if v.constraint_type == 'sequential']

    # 时限遵守 (100 - 每个违反扣20分)
    temporal_score = max(0.0, 100.0 - len(temporal_violations) * 20)

    # 步骤完整 (已完成+跳过 / 总数)
    executed = len(execution.get_executed_step_ids())
    skipped = len(execution.get_skipped_step_ids())
    completeness_score = ((executed + skipped * 0.5) / total_steps) * 100.0

    # 互斥规避 (100 - 每个违反扣25分)
    mutex_score = max(0.0, 100.0 - len(mutex_violations) * 25)

    # 顺序正确 (100 - 每个违反扣15分)
    sequential_score = max(0.0, 100.0 - len(sequential_violations) * 15)

    return {
        'temporal': temporal_score,
        'completeness': completeness_score,
        'mutex': mutex_score,
        'sequential': sequential_score,
    }


def _get_scores_array(scores: dict[str, float]) -> np.ndarray:
    """将得分字典转为雷达图数组"""
    return np.array([scores.get(k, 0.0) for k in DIMENSION_KEYS])


def draw_radar(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    figsize: tuple = (8, 8),
    title: Optional[str] = None,
) -> plt.Figure:
    """绘制单患者约束满足度雷达图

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
        title = f"约束满足度雷达图 - 患者 {execution.patient_id}"

    scores = _calculate_dimension_scores(pathway, execution, result)
    values = _get_scores_array(scores)
    values = np.concatenate((values, [values[0]]))  # 闭合

    N = len(DIMENSION_KEYS)
    angles = np.linspace(0, 2 * np.pi, N, endpoint=False).tolist()
    angles += angles[:1]  # 闭合

    fig, ax = plt.subplots(figsize=figsize, subplot_kw=dict(polar=True))

    # 填充区域
    ax.fill(angles, values, color=COLOR_FILL, alpha=0.25)
    # 边界线
    ax.plot(angles, values, color=COLOR_LINE, linewidth=2)

    # 维度标签
    ax.set_thetagrids(
        np.degrees(angles[:-1]),
        DIMENSION_LABELS,
        fontsize=11,
        color=COLOR_TEXT,
    )

    # 设置 radial 刻度 (0-100)
    ax.set_ylim(0, 100)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(['20', '40', '60', '80', '100'], fontsize=8, color='#9E9E9E')

    # 标注各维度得分
    for i, (angle, label) in enumerate(zip(angles[:-1], DIMENSION_LABELS)):
        score = scores[DIMENSION_KEYS[i]]
        ax.annotate(
            f'{score:.0f}',
            xy=(angle, score),
            xytext=(angle, score + 8),
            ha='center',
            va='bottom',
            fontsize=10,
            color=COLOR_LINE,
            fontweight='bold',
        )

    # 标题
    ax.set_title(
        title,
        fontsize=13,
        fontweight='bold',
        pad=20,
        color=COLOR_TEXT,
    )

    # 添加总分信息
    overall_score = result.score
    deviation_count = len(result.violations)
    info_text = f"总分: {overall_score:.1f}分 | 违反: {deviation_count}项"
    fig.text(0.5, 0.02, info_text, ha='center', fontsize=10, color=COLOR_TEXT)

    plt.tight_layout()
    return fig


def draw_multi_patient_radar(
    pathways: list[PathDefinition],
    executions: list[PatientExecution],
    results: list[SolveResult],
    figsize: tuple = (10, 10),
    title: Optional[str] = None,
) -> plt.Figure:
    """绘制多患者约束满足度雷达图（对比）

    Args:
        pathways: 路径定义列表
        executions: 患者执行记录列表
        results: 求解结果列表
        figsize: 图表大小 (宽, 高)
        title: 图表标题

    Returns:
        matplotlib Figure 对象
    """
    if len(pathways) != len(executions) != len(results):
        raise ValueError("pathways, executions, results 长度必须一致")
    if not pathways:
        raise ValueError("至少需要一个患者数据")

    if title is None:
        patient_ids = [e.patient_id for e in executions]
        title = f"多患者约束满足度对比 - {', '.join(patient_ids)}"

    N = len(DIMENSION_KEYS)
    angles = np.linspace(0, 2 * np.pi, N, endpoint=False).tolist()
    angles_closed = angles + angles[:1]

    fig, ax = plt.subplots(figsize=figsize, subplot_kw=dict(polar=True))

    # 为每个患者绘制一条曲线
    for i, (pathway, execution, result) in enumerate(zip(pathways, executions, results)):
        scores = _calculate_dimension_scores(pathway, execution, result)
        values = _get_scores_array(scores)
        values = np.concatenate((values, [values[0]]))

        color = PATIENT_COLORS[i % len(PATIENT_COLORS)]
        label = f"{execution.patient_id} ({result.score:.0f}分)"

        ax.fill(angles_closed, values, color=color, alpha=0.1)
        ax.plot(angles_closed, values, color=color, linewidth=2, label=label, marker='o', markersize=4)

    # 维度标签
    ax.set_thetagrids(
        np.degrees(angles),
        DIMENSION_LABELS,
        fontsize=11,
        color=COLOR_TEXT,
    )

    ax.set_ylim(0, 100)
    ax.set_yticks([20, 40, 60, 80, 100])
    ax.set_yticklabels(['20', '40', '60', '80', '100'], fontsize=8, color='#9E9E9E')

    # 图例
    ax.legend(
        loc='upper right',
        bbox_to_anchor=(1.3, 1.1),
        fontsize=9,
        framealpha=0.9,
    )

    ax.set_title(title, fontsize=13, fontweight='bold', pad=20, color=COLOR_TEXT)

    plt.tight_layout()
    return fig


def draw_radar_to_file(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    output_path: str,
    figsize: tuple = (8, 8),
    dpi: int = 150,
) -> None:
    """绘制雷达图并保存到文件

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果
        output_path: 输出文件路径
        figsize: 图表大小
        dpi: 图片分辨率
    """
    fig = draw_radar(pathway, execution, result, figsize)
    fig.savefig(
        output_path,
        dpi=dpi,
        bbox_inches='tight',
        facecolor='white',
        edgecolor='none',
    )
    plt.close(fig)


def draw_radar_to_bytes(
    pathway: PathDefinition,
    execution: PatientExecution,
    result: SolveResult,
    figsize: tuple = (8, 8),
    dpi: int = 100,
) -> bytes:
    """绘制雷达图并返回字节数据

    Args:
        pathway: 路径定义
        execution: 患者执行记录
        result: 求解结果
        figsize: 图表大小
        dpi: 图片分辨率

    Returns:
        PNG 格式的字节数据
    """
    fig = draw_radar(pathway, execution, result, figsize)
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
