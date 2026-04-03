"""临床路径约束求解器 - CLI 主入口

支持 analyze（单患者分析）、batch（批量分析）、report（汇总报表）三个子命令。
"""

import json
import sys
from pathlib import Path
from typing import Optional

import click

from src.config_loader import load_path_definition, load_patient_execution
from src.solver import solve_pathway
from src.explainer import explain_result, get_quick_summary, ViolationExplainer
from src.adapters.csv_adapter import load_executions_from_csv


@click.group()
@click.version_option(version="1.0.0")
def cli():
    """临床路径约束求解器

    将临床路径约束（步骤、时限、互斥）建模为约束满足问题（CSP），
    读取HIS医嘱数据，对每个患者计算路径约束满足度，
    输出偏差变量组合及归因说明。
    """
    pass


@cli.command()
@click.option(
    '--pathway', '-p',
    type=click.Path(exists=True),
    required=True,
    help='路径定义文件（YAML 或 JSON）'
)
@click.option(
    '--data', '-d',
    type=click.Path(exists=True),
    required=True,
    help='患者执行记录文件（CSV 或 JSON）'
)
@click.option(
    '--patient-id', '-i',
    type=str,
    help='指定患者ID（不指定则分析第一个患者）'
)
@click.option(
    '--output', '-o',
    type=click.Path(),
    help='输出文件路径（不指定则输出到 stdout）'
)
@click.option(
    '--verbose', '-v',
    is_flag=True,
    help='输出详细信息'
)
def analyze(pathway: str, data: str, patient_id: Optional[str], output: Optional[str], verbose: bool):
    """分析单个患者的路径约束满足度

    示例：
        cp-constraint-solver analyze -p pathway.yaml -d execution.csv
        cp-constraint-solver analyze -p pathway.yaml -d execution.csv -i P1001 -o result.json
    """
    try:
        # 加载路径定义
        pathway_obj = load_path_definition(pathway)
        if verbose:
            click.echo(f"已加载路径定义：{pathway_obj.name}（{pathway_obj.version}）")
            click.echo(f"  步骤数量：{len(pathway_obj.steps)}")
            click.echo(f"  约束数量：{len(pathway_obj.constraints)}")

        # 加载执行记录
        exec_data = load_patient_execution(data)
        if not exec_data:
            click.echo("错误：执行记录为空", err=True)
            sys.exit(1)

        # 选择患者
        if patient_id:
            patient_exec = None
            for pe in exec_data:
                if pe.patient_id == patient_id:
                    patient_exec = pe
                    break
            if not patient_exec:
                click.echo(f"错误：未找到患者 {patient_id}", err=True)
                sys.exit(1)
        else:
            patient_exec = exec_data[0]
            if verbose:
                click.echo(f"分析第一个患者：{patient_exec.patient_id}")

        if verbose:
            click.echo(f"患者ID：{patient_exec.patient_id}")
            click.echo(f"路径ID：{patient_exec.pathway_id}")
            click.echo(f"执行步骤数：{len(patient_exec.step_executions)}")

        # 求解
        result = solve_pathway(pathway_obj, patient_exec)

        # 生成报告
        report = explain_result(pathway_obj, patient_exec, result)

        # 输出结果
        if output:
            output_path = Path(output)
            if output_path.suffix.lower() == '.json':
                # JSON 格式输出
                result_dict = {
                    'patient_id': result.patient_id,
                    'feasible': result.feasible,
                    'score': result.score,
                    'violations': [
                        {
                            'constraint_type': v.constraint_type,
                            'source_step_id': v.source_step_id,
                            'target_step_id': v.target_step_id,
                            'severity': v.severity,
                            'description': v.description,
                            'suggestion': v.suggestion,
                        }
                        for v in result.violations
                    ],
                    'mcs': result.mcs,
                    'solving_time_ms': result.solving_time_ms,
                }
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(result_dict, f, ensure_ascii=False, indent=2)
            else:
                # 文本格式输出
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(report)
            click.echo(f"结果已保存到：{output}")
        else:
            click.echo(report)

    except Exception as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command()
@click.option(
    '--pathway', '-p',
    type=click.Path(exists=True),
    required=True,
    help='路径定义文件（YAML 或 JSON）'
)
@click.option(
    '--data', '-d',
    type=click.Path(exists=True),
    required=True,
    help='患者执行记录文件（CSV 或 JSON）'
)
@click.option(
    '--output', '-o',
    type=click.Path(),
    help='输出文件路径（不指定则输出到 stdout）'
)
@click.option(
    '--verbose', '-v',
    is_flag=True,
    help='输出详细信息'
)
def batch(pathway: str, data: str, output: Optional[str], verbose: bool):
    """批量分析多个患者的路径约束满足度

    示例：
        cp-constraint-solver batch -p pathway.yaml -d executions.csv
        cp-constraint-solver batch -p pathway.yaml -d executions.csv -o batch_result.json
    """
    try:
        # 加载路径定义
        pathway_obj = load_path_definition(pathway)
        if verbose:
            click.echo(f"已加载路径定义：{pathway_obj.name}（{pathway_obj.version}）")

        # 加载执行记录
        exec_data = load_patient_execution(data)
        if not exec_data:
            click.echo("错误：执行记录为空", err=True)
            sys.exit(1)

        if verbose:
            click.echo(f"待分析患者数：{len(exec_data)}")

        # 批量分析
        results = []
        for i, patient_exec in enumerate(exec_data):
            if verbose:
                click.echo(f"分析中 [{i+1}/{len(exec_data)}]：{patient_exec.patient_id} ...", nl=False)

            result = solve_pathway(pathway_obj, patient_exec)
            results.append(result)

            if verbose:
                summary = get_quick_summary(result)
                click.echo(f" {summary}")

        # 输出汇总
        total = len(results)
        avg_score = sum(r.score for r in results) / total if total > 0 else 0
        feasible_count = sum(1 for r in results if r.feasible)
        violation_count = sum(r.get_deviation_count() for r in results)
        critical_count = sum(len(r.get_critical_violations()) for r in results)

        # 按得分排序
        sorted_results = sorted(results, key=lambda r: r.score)
        lowest_results = sorted_results[:5] if len(sorted_results) >= 5 else sorted_results

        # 构建报告
        report_lines = []
        report_lines.append("=" * 60)
        report_lines.append("批量分析汇总报告")
        report_lines.append("=" * 60)
        report_lines.append(f"\n路径名称：{pathway_obj.name}（版本：{pathway_obj.version}）")
        report_lines.append(f"分析患者数：{total}")
        report_lines.append(f"\n【汇总统计】")
        report_lines.append(f"  平均得分：{avg_score:.1f}")
        report_lines.append(f"  可行路径：{feasible_count} / {total}")
        report_lines.append(f"  总偏差数：{violation_count}")
        report_lines.append(f"  严重偏差：{critical_count}")
        report_lines.append(f"\n【得分分布】")
        score_ranges = [
            (90, 100, "优秀"),
            (70, 90, "良好"),
            (50, 70, "一般"),
            (30, 50, "较差"),
            (0, 30, "不合格"),
        ]
        for low, high, label in score_ranges:
            count = sum(1 for r in results if low <= r.score < high)
            pct = count / total * 100 if total > 0 else 0
            report_lines.append(f"  {low}-{high}分（{label}）：{count}人（{pct:.1f}%）")

        report_lines.append(f"\n【低分患者 TOP 5】（需重点关注）")
        for r in lowest_results:
            critical = r.get_critical_violations()
            critical_str = f"，严重偏差{len(critical)}项" if critical else ""
            report_lines.append(f"  {r.patient_id}：{r.score:.0f}分（偏差{r.get_deviation_count()}项{critical_str}）")

        report_lines.append("\n" + "=" * 60)

        report_text = "\n".join(report_lines)

        # 输出结果
        if output:
            output_path = Path(output)
            if output_path.suffix.lower() == '.json':
                # JSON 格式输出
                results_dict = [
                    {
                        'patient_id': r.patient_id,
                        'feasible': r.feasible,
                        'score': r.score,
                        'violations': [
                            {
                                'constraint_type': v.constraint_type,
                                'source_step_id': v.source_step_id,
                                'target_step_id': v.target_step_id,
                                'severity': v.severity,
                                'description': v.description,
                                'suggestion': v.suggestion,
                            }
                            for v in r.violations
                        ],
                        'solving_time_ms': r.solving_time_ms,
                    }
                    for r in results
                ]
                summary_dict = {
                    'pathway_id': pathway_obj.id,
                    'pathway_name': pathway_obj.name,
                    'total_patients': total,
                    'avg_score': avg_score,
                    'feasible_count': feasible_count,
                    'total_violations': violation_count,
                    'critical_violations': critical_count,
                    'results': results_dict,
                }
                with open(output_path, 'w', encoding='utf-8') as f:
                    json.dump(summary_dict, f, ensure_ascii=False, indent=2)
            else:
                # 文本格式输出
                with open(output_path, 'w', encoding='utf-8') as f:
                    f.write(report_text)
            click.echo(f"结果已保存到：{output}")
        else:
            click.echo(report_text)

    except Exception as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


@cli.command()
@click.option(
    '--pathway', '-p',
    type=click.Path(exists=True),
    required=True,
    help='路径定义文件（YAML 或 JSON）'
)
@click.option(
    '--data', '-d',
    type=click.Path(exists=True),
    required=True,
    help='患者执行记录文件（CSV 或 JSON）'
)
@click.option(
    '--output', '-o',
    type=click.Path(),
    help='输出文件路径（不指定则输出到 stdout）'
)
@click.option(
    '--verbose', '-v',
    is_flag=True,
    help='输出详细信息'
)
def report(pathway: str, data: str, output: Optional[str], verbose: bool):
    """生成路径执行质量汇总报表

    与 batch 命令类似，但输出格式更适合科主任和医保办人员阅读。
    包含偏差类型分布、整改建议汇总等。

    示例：
        cp-constraint-solver report -p pathway.yaml -d executions.csv
        cp-constraint-solver report -p pathway.yaml -d executions.csv -o report.txt
    """
    try:
        # 加载路径定义
        pathway_obj = load_path_definition(pathway)

        # 加载执行记录
        exec_data = load_patient_execution(data)
        if not exec_data:
            click.echo("错误：执行记录为空", err=True)
            sys.exit(1)

        # 批量分析
        results = []
        for patient_exec in exec_data:
            result = solve_pathway(pathway_obj, patient_exec)
            results.append(result)

        # 分析偏差类型分布
        violation_types: dict[str, int] = {}
        for r in results:
            for v in r.violations:
                vtype = v.constraint_type
                violation_types[vtype] = violation_types.get(vtype, 0) + 1

        # 收集所有整改建议
        all_suggestions: dict[str, int] = {}
        for r in results:
            explainer = ViolationExplainer(pathway_obj, exec_data[results.index(r)])
            suggestions = explainer.generate_suggestions(r.violations)
            for s in suggestions:
                all_suggestions[s] = all_suggestions.get(s, 0) + 1

        # 按出现频率排序建议
        sorted_suggestions = sorted(all_suggestions.items(), key=lambda x: x[1], reverse=True)

        # 构建报表
        from datetime import datetime

        report_lines = []
        report_lines.append("=" * 70)
        report_lines.append("临床路径执行质量汇总报表")
        report_lines.append("=" * 70)
        report_lines.append(f"\n报表生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        report_lines.append(f"路径名称：{pathway_obj.name}（版本：{pathway_obj.version}）")
        report_lines.append(f"路径描述：{pathway_obj.description or '无'}")
        report_lines.append(f"\n{'─' * 70}")
        report_lines.append("一、患者执行概况")
        report_lines.append(f"{'─' * 70}")

        total = len(results)
        avg_score = sum(r.score for r in results) / total if total > 0 else 0
        feasible_count = sum(1 for r in results if r.feasible)
        total_violations = sum(r.get_deviation_count() for r in results)

        report_lines.append(f"  分析患者数：{total} 人")
        report_lines.append(f"  平均得分：{avg_score:.1f} / 100")
        report_lines.append(f"  可行路径：{feasible_count} 人（{feasible_count/total*100:.1f}%）")
        report_lines.append(f"  存在偏差：{total - feasible_count} 人（{(total-feasible_count)/total*100:.1f}%）")
        report_lines.append(f"  偏差条目：{total_violations} 项")

        # 得分分布
        report_lines.append(f"\n{'─' * 70}")
        report_lines.append("二、得分分布")
        report_lines.append(f"{'─' * 70}")

        score_ranges = [
            (90, 100, "优秀"),
            (70, 90, "良好"),
            (50, 70, "一般"),
            (30, 50, "较差"),
            (0, 30, "不合格"),
        ]
        for low, high, label in score_ranges:
            count = sum(1 for r in results if low <= r.score < high)
            pct = count / total * 100 if total > 0 else 0
            bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
            report_lines.append(f"  {low:3d}-{high:3d}分（{label}）：{count:3d}人 {bar} {pct:5.1f}%")

        # 偏差类型分布
        report_lines.append(f"\n{'─' * 70}")
        report_lines.append("三、偏差类型分布")
        report_lines.append(f"{'─' * 70}")

        vtype_names = {
            'mutex': '互斥违反',
            'temporal': '时限偏差',
            'sequential': '顺序偏差',
            'skip': '跳步',
            'incomplete': '未完成',
            'infeasibility': '逻辑冲突',
        }
        total_vtype = sum(violation_types.values()) if violation_types else 1
        sorted_vtypes = sorted(violation_types.items(), key=lambda x: x[1], reverse=True)
        for vtype, count in sorted_vtypes:
            name = vtype_names.get(vtype, vtype)
            pct = count / total_vtype * 100
            bar = "█" * int(pct / 5) + "░" * (20 - int(pct / 5))
            report_lines.append(f"  {name}：{count:3d}项 {bar} {pct:5.1f}%")

        # 整改建议汇总
        report_lines.append(f"\n{'─' * 70}")
        report_lines.append("四、整改建议汇总")
        report_lines.append(f"{'─' * 70}")

        if sorted_suggestions:
            for i, (suggestion, count) in enumerate(sorted_suggestions[:10], 1):
                report_lines.append(f"  {i}. {suggestion}（涉及 {count} 例）")
            if len(sorted_suggestions) > 10:
                report_lines.append(f"  ... （共 {len(sorted_suggestions)} 项整改建议）")
        else:
            report_lines.append("  无偏差，无需整改。")

        # 严重偏差患者清单
        critical_patients = [(r, r.get_critical_violations()) for r in results if r.get_critical_violations()]
        if critical_patients:
            report_lines.append(f"\n{'─' * 70}")
            report_lines.append("五、严重偏差患者清单（需重点关注）")
            report_lines.append(f"{'─' * 70}")

            for r, critical in critical_patients:
                report_lines.append(f"\n  患者ID：{r.patient_id}（得分：{r.score:.0f}）")
                for v in critical:
                    step_names = []
                    for step_id in v.violated_steps:
                        step = pathway_obj.get_step(step_id)
                        step_names.append(step.name if step else step_id)
                    vname = vtype_names.get(v.constraint_type, v.constraint_type)
                    report_lines.append(f"    - 【{vname}】{'/'.join(step_names)}")

        report_lines.append("\n" + "=" * 70)
        report_lines.append("报表生成完成")
        report_lines.append("=" * 70)

        report_text = "\n".join(report_lines)

        # 输出结果
        if output:
            output_path = Path(output)
            with open(output_path, 'w', encoding='utf-8') as f:
                f.write(report_text)
            click.echo(f"报表已保存到：{output}")
        else:
            click.echo(report_text)

    except Exception as e:
        click.echo(f"错误：{e}", err=True)
        if verbose:
            import traceback
            traceback.print_exc()
        sys.exit(1)


def main():
    """CLI 主入口函数"""
    cli()


if __name__ == '__main__':
    main()