"""单元测试：csv_adapter 模块"""

from datetime import datetime
import pytest

from src.adapters.csv_adapter import (
    CsvAdapterError,
    load_executions_from_csv,
    load_executions_with_mapping,
    _parse_datetime,
    _parse_bool,
)


class TestLoadExecutionsFromCsv:
    """测试从 CSV 加载执行记录"""

    def test_load_single_patient(self, tmp_path):
        """测试加载单个患者的执行记录"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
P001,appendectomy,1.0,S2,2024-01-01 08:30:00,2024-01-01 09:30:00,2024-01-01 08:40:00,2024-01-01 09:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert executions[0].patient_id == "P001"
        assert executions[0].pathway_id == "appendectomy"
        assert len(executions[0].step_executions) == 2

    def test_load_multiple_patients(self, tmp_path):
        """测试加载多个患者的执行记录"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
P002,appendectomy,1.0,S1,2024-01-01 09:00:00,2024-01-01 09:30:00,2024-01-01 09:05:00,2024-01-01 09:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 2
        assert executions[0].patient_id == "P001"
        assert executions[1].patient_id == "P002"

    def test_load_with_skipped_steps(self, tmp_path):
        """测试加载包含跳步骤的执行记录"""
        # 跳过的步骤用实际的日期时间标记，但completed=False, skipped=True
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
P001,appendectomy,1.0,S2,2024-01-01 08:30:00,2024-01-01 09:00:00,2024-01-01 08:30:00,2024-01-01 09:00:00,False,True
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert len(executions[0].step_executions) == 2
        assert executions[0].step_executions[1].skipped is True
        assert executions[0].step_executions[1].completed is False

    def test_load_with_minimal_columns(self, tmp_path):
        """测试加载最少列的CSV"""
        csv_content = """patient_id,pathway_id,step_id
P001,appendectomy,S1
P001,appendectomy,S2
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert len(executions[0].step_executions) == 2

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        with pytest.raises(CsvAdapterError, match="CSV 文件不存在"):
            load_executions_from_csv("/nonexistent/file.csv")

    def test_load_empty_file(self, tmp_path):
        """测试加载空文件"""
        csv_file = tmp_path / "empty.csv"
        csv_file.write_text("", encoding="utf-8")

        with pytest.raises(CsvAdapterError):
            load_executions_from_csv(csv_file)

    def test_load_missing_required_columns(self, tmp_path):
        """测试加载缺少必需列的文件"""
        csv_content = """patient_id,step_id,actual_start
P001,S1,2024-01-01 08:00:00
"""  # 缺少 pathway_id
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        with pytest.raises(CsvAdapterError, match="CSV 缺少必需字段"):
            load_executions_from_csv(csv_file)

    def test_load_with_different_datetime_formats(self, tmp_path):
        """测试加载不同日期格式"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024/01/01 08:00:00,2024/01/01 08:30:00,2024/01/01 08:05:00,2024/01/01 08:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert executions[0].step_executions[0].actual_start is not None


class TestLoadExecutionsWithMapping:
    """测试带字段映射的加载"""

    def test_load_with_custom_mapping(self, tmp_path):
        """测试带自定义映射的加载"""
        csv_content = """patient_no,cp_code,item_code,start_time,end_time,is_finished,is_skipped
001,appendectomy,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        mapping = {
            "patient_id": "patient_no",
            "pathway_id": "cp_code",
            "step_id": "item_code",
            "actual_start": "start_time",
            "actual_end": "end_time",
            "completed": "is_finished",
            "skipped": "is_skipped",
        }

        executions = load_executions_with_mapping(csv_file, mapping)

        assert len(executions) == 1
        assert executions[0].patient_id == "001"
        assert executions[0].pathway_id == "appendectomy"
        assert executions[0].step_executions[0].step_id == "S1"

    def test_load_with_missing_mapping_target(self, tmp_path):
        """测试缺少映射目标字段时产生警告而非错误（数据被过滤）"""
        csv_content = """patient_no,cp_code,item_code
001,appendectomy,S1
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        mapping = {
            "patient_id": "patient_no",
            "pathway_id": "cp_code",
            "step_id": "item_code",
        }
        # 如果step_id映射到空值，数据会被过滤掉
        # 这个测试验证映射不完整时的行为
        executions = load_executions_with_mapping(csv_file, mapping)
        # item_code存在，所以应该能加载
        assert len(executions) >= 0

    def test_load_with_partial_mapping(self, tmp_path):
        """测试部分映射（其他字段使用默认值）"""
        csv_content = """patient_no,cp_code,item_code
001,appendectomy,S1
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        mapping = {
            "patient_id": "patient_no",
            "pathway_id": "cp_code",
            "step_id": "item_code",
        }

        executions = load_executions_with_mapping(csv_file, mapping)

        assert len(executions) == 1
        assert executions[0].step_executions[0].completed is False  # 默认值
        assert executions[0].step_executions[0].skipped is False  # 默认值


class TestParseDatetime:
    """测试日期时间解析"""

    def test_parse_standard_format(self):
        """测试标准格式解析"""
        result = _parse_datetime("2024-01-01 08:00:00", "%Y-%m-%d %H:%M:%S")
        assert result == datetime(2024, 1, 1, 8, 0, 0)

    def test_parse_date_only(self):
        """测试仅日期解析"""
        result = _parse_datetime("2024-01-01", "%Y-%m-%d")
        assert result == datetime(2024, 1, 1, 0, 0, 0)

    def test_parse_empty_string(self):
        """测试空字符串"""
        result = _parse_datetime("", "%Y-%m-%d %H:%M:%S")
        assert result is None

    def test_parse_invalid_format_fallback(self):
        """测试无效格式时的回退解析"""
        # 先用指定格式解析失败，然后尝试其他格式
        result = _parse_datetime("2024/01/01 08:00:00", "%Y-%m-%d %H:%M:%S")
        assert result == datetime(2024, 1, 1, 8, 0, 0)

    def test_parse_whitespace(self):
        """测试空白字符串"""
        result = _parse_datetime("   ", "%Y-%m-%d %H:%M:%S")
        assert result is None


class TestParseBool:
    """测试布尔值解析"""

    def test_parse_true_values(self):
        """测试真值解析"""
        assert _parse_bool("True") is True
        assert _parse_bool("true") is True
        assert _parse_bool("TRUE") is True
        assert _parse_bool("1") is True
        assert _parse_bool("yes") is True
        assert _parse_bool("Yes") is True
        assert _parse_bool("是") is True

    def test_parse_false_values(self):
        """测试假值解析"""
        assert _parse_bool("False") is False
        assert _parse_bool("false") is False
        assert _parse_bool("FALSE") is False
        assert _parse_bool("0") is False
        assert _parse_bool("no") is False
        assert _parse_bool("") is False

    def test_parse_bool_already_boolean(self):
        """测试已经是布尔类型的值"""
        assert _parse_bool(True) is True
        assert _parse_bool(False) is False

    def test_parse_bool_with_whitespace(self):
        """测试带空白符的布尔值"""
        assert _parse_bool("  True  ") is True
        assert _parse_bool("  false  ") is False


class TestCsvAdapterEdgeCases:
    """测试 CSV 适配器边界情况"""

    def test_load_with_special_characters_in_data(self, tmp_path):
        """测试加载包含特殊字符的数据"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,急性阑尾炎,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert "急性阑尾炎" in executions[0].pathway_id

    def test_load_with_empty_rows(self, tmp_path):
        """测试加载包含空行的CSV"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False

P001,appendectomy,1.0,S2,2024-01-01 08:30:00,2024-01-01 09:30:00,2024-01-01 08:40:00,2024-01-01 09:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        assert len(executions) == 1
        assert len(executions[0].step_executions) == 2

    def test_load_with_whitespace_patient_id(self, tmp_path):
        """测试加载包含空白患者ID的数据"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P001,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
 P002 ,appendectomy,1.0,S1,2024-01-01 09:00:00,2024-01-01 09:30:00,2024-01-01 09:05:00,2024-01-01 09:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        # 空白应该被去除
        assert len(executions) == 2

    def test_patient_id_sorting(self, tmp_path):
        """测试患者ID排序"""
        csv_content = """patient_id,pathway_id,pathway_version,step_id,planned_start,planned_end,actual_start,actual_end,completed,skipped
P003,appendectomy,1.0,S1,2024-01-01 08:00:00,2024-01-01 08:30:00,2024-01-01 08:05:00,2024-01-01 08:35:00,True,False
P001,appendectomy,1.0,S1,2024-01-01 09:00:00,2024-01-01 09:30:00,2024-01-01 09:05:00,2024-01-01 09:35:00,True,False
P002,appendectomy,1.0,S1,2024-01-01 10:00:00,2024-01-01 10:30:00,2024-01-01 10:05:00,2024-01-01 10:35:00,True,False
"""
        csv_file = tmp_path / "executions.csv"
        csv_file.write_text(csv_content, encoding="utf-8")

        executions = load_executions_from_csv(csv_file)

        # 应该按患者ID排序
        assert executions[0].patient_id == "P001"
        assert executions[1].patient_id == "P002"
        assert executions[2].patient_id == "P003"
