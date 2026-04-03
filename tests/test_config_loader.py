"""单元测试：config_loader 模块"""

import json
import pytest
import yaml

from src.config_loader import (
    ConfigLoaderError,
    load_yaml,
    load_json,
    load_path_definition,
    load_path_definition_from_dict,
    _parse_path_step,
    _parse_path_constraint,
)


class TestLoadYaml:
    """测试 YAML 文件加载"""

    def test_load_valid_yaml(self, tmp_path):
        """测试加载有效的 YAML 文件"""
        yaml_content = {
            "id": "test",
            "name": "测试",
            "steps": [{"id": "S1", "name": "步骤1", "duration_min": 30}],
        }
        yaml_file = tmp_path / "test.yaml"
        yaml_file.write_text(yaml.dump(yaml_content), encoding="utf-8")

        result = load_yaml(yaml_file)
        assert result["id"] == "test"
        assert result["name"] == "测试"
        assert len(result["steps"]) == 1

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        with pytest.raises(ConfigLoaderError, match="文件不存在"):
            load_yaml("/nonexistent/path.yaml")

    def test_load_invalid_yaml(self, tmp_path):
        """测试加载无效的 YAML 文件"""
        yaml_file = tmp_path / "invalid.yaml"
        yaml_file.write_text("invalid: yaml: content: [", encoding="utf-8")

        with pytest.raises(ConfigLoaderError, match="YAML 解析失败"):
            load_yaml(yaml_file)


class TestLoadJson:
    """测试 JSON 文件加载"""

    def test_load_valid_json(self, tmp_path):
        """测试加载有效的 JSON 文件"""
        json_content = {
            "id": "test",
            "name": "测试",
            "steps": [{"id": "S1", "name": "步骤1", "duration_min": 30}],
        }
        json_file = tmp_path / "test.json"
        json_file.write_text(json.dumps(json_content), encoding="utf-8")

        result = load_json(json_file)
        assert result["id"] == "test"
        assert result["name"] == "测试"

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        with pytest.raises(ConfigLoaderError, match="文件不存在"):
            load_json("/nonexistent/path.json")

    def test_load_invalid_json(self, tmp_path):
        """测试加载无效的 JSON 文件"""
        json_file = tmp_path / "invalid.json"
        json_file.write_text("{ invalid json }", encoding="utf-8")

        with pytest.raises(ConfigLoaderError, match="JSON 解析失败"):
            load_json(json_file)


class TestParsePathStep:
    """测试步骤解析"""

    def test_parse_valid_step(self):
        """测试解析有效的步骤"""
        step_data = {
            "id": "S1",
            "name": "入院评估",
            "duration_min": 30,
            "max_start_offset": 60,
            "requires": ["S0"],
            "mutex_with": ["S2"],
        }
        step = _parse_path_step(step_data)

        assert step.id == "S1"
        assert step.name == "入院评估"
        assert step.duration_min == 30
        assert step.max_start_offset == 60
        assert step.requires == ["S0"]
        assert step.mutex_with == ["S2"]

    def test_parse_step_missing_required_field(self):
        """测试解析缺少必需字段的步骤"""
        step_data = {"id": "S1", "name": "测试"}  # 缺少 duration_min

        with pytest.raises(ConfigLoaderError, match="步骤缺少必需字段"):
            _parse_path_step(step_data)

    def test_parse_step_with_defaults(self):
        """测试解析带默认值的步骤"""
        step_data = {"id": "S1", "name": "测试", "duration_min": 30}
        step = _parse_path_step(step_data)

        assert step.requires == []
        assert step.mutex_with == []


class TestParsePathConstraint:
    """测试约束解析"""

    def test_parse_temporal_constraint(self):
        """测试解析时限约束"""
        constraint_data = {
            "type": "temporal",
            "source_step_id": "S1",
            "target_step_id": "S2",
            "min_gap": 30,
            "max_gap": 60,
            "description": "测试约束",
        }
        constraint = _parse_path_constraint(constraint_data)

        assert constraint.type == "temporal"
        assert constraint.source_step_id == "S1"
        assert constraint.target_step_id == "S2"
        assert constraint.min_gap == 30
        assert constraint.max_gap == 60

    def test_parse_mutex_constraint(self):
        """测试解析互斥约束"""
        constraint_data = {
            "type": "mutex",
            "source_step_id": "S1",
            "target_step_id": "S2",
        }
        constraint = _parse_path_constraint(constraint_data)

        assert constraint.type == "mutex"
        assert constraint.source_step_id == "S1"
        assert constraint.target_step_id == "S2"

    def test_parse_constraint_invalid_type(self):
        """测试解析无效的约束类型"""
        constraint_data = {
            "type": "invalid_type",
            "source_step_id": "S1",
        }

        with pytest.raises(Exception):  # pydantic ValidationError
            _parse_path_constraint(constraint_data)

    def test_parse_constraint_missing_source(self):
        """测试解析缺少源步骤的约束"""
        constraint_data = {"type": "temporal", "target_step_id": "S2"}

        with pytest.raises(ConfigLoaderError, match="约束缺少必需字段"):
            _parse_path_constraint(constraint_data)


class TestLoadPathDefinition:
    """测试路径定义加载"""

    def test_load_yaml_path_definition(self, tmp_path):
        """测试从 YAML 加载路径定义"""
        pathway_data = {
            "id": "appendectomy",
            "name": "阑尾炎路径",
            "version": "1.0",
            "steps": [
                {"id": "S1", "name": "入院评估", "duration_min": 30},
                {"id": "S2", "name": "术前检查", "duration_min": 60},
            ],
            "constraints": [
                {"type": "temporal", "source_step_id": "S1", "target_step_id": "S2", "min_gap": 30},
            ],
        }
        yaml_file = tmp_path / "pathway.yaml"
        yaml_file.write_text(yaml.dump(pathway_data), encoding="utf-8")

        pathway = load_path_definition(yaml_file)

        assert pathway.id == "appendectomy"
        assert pathway.name == "阑尾炎路径"
        assert len(pathway.steps) == 2
        assert len(pathway.constraints) == 1

    def test_load_json_path_definition(self, tmp_path):
        """测试从 JSON 加载路径定义"""
        pathway_data = {
            "id": "cholecystectomy",
            "name": "胆囊切除路径",
            "version": "1.0",
            "steps": [
                {"id": "S1", "name": "入院评估", "duration_min": 30},
            ],
        }
        json_file = tmp_path / "pathway.json"
        json_file.write_text(json.dumps(pathway_data), encoding="utf-8")

        pathway = load_path_definition(json_file)

        assert pathway.id == "cholecystectomy"
        assert pathway.name == "胆囊切除路径"

    def test_load_path_definition_invalid_reference(self, tmp_path):
        """测试加载引用不存在的步骤的路径定义"""
        pathway_data = {
            "id": "test",
            "name": "测试",
            "steps": [
                {"id": "S1", "name": "步骤1", "duration_min": 30, "requires": ["S999"]},
            ],
        }
        yaml_file = tmp_path / "pathway.yaml"
        yaml_file.write_text(yaml.dump(pathway_data), encoding="utf-8")

        with pytest.raises(ConfigLoaderError, match="路径定义引用错误"):
            load_path_definition(yaml_file)

    def test_load_path_definition_circular_dependency(self, tmp_path):
        """测试加载有循环依赖的路径定义"""
        pathway_data = {
            "id": "test",
            "name": "测试",
            "steps": [
                {"id": "S1", "name": "步骤1", "duration_min": 30, "requires": ["S2"]},
                {"id": "S2", "name": "步骤2", "duration_min": 30, "requires": ["S1"]},
            ],
        }
        yaml_file = tmp_path / "pathway.yaml"
        yaml_file.write_text(yaml.dump(pathway_data), encoding="utf-8")

        with pytest.raises(ConfigLoaderError, match="路径定义存在循环依赖"):
            load_path_definition(yaml_file)

    def test_load_path_definition_auto_format_detection(self, tmp_path):
        """测试自动检测文件格式"""
        pathway_data = {
            "id": "test",
            "name": "测试",
            "steps": [{"id": "S1", "name": "步骤1", "duration_min": 30}],
        }
        yaml_file = tmp_path / "pathway.yml"  # .yml 扩展名
        yaml_file.write_text(yaml.dump(pathway_data), encoding="utf-8")

        pathway = load_path_definition(yaml_file)
        assert pathway.id == "test"


class TestLoadPathDefinitionFromDict:
    """测试从字典加载路径定义"""

    def test_load_from_valid_dict(self):
        """测试从有效字典加载"""
        data = {
            "id": "test",
            "name": "测试路径",
            "steps": [
                {"id": "S1", "name": "步骤1", "duration_min": 30},
            ],
        }
        pathway = load_path_definition_from_dict(data)

        assert pathway.id == "test"
        assert pathway.name == "测试路径"

    def test_load_from_dict_missing_id(self):
        """测试从缺少ID的字典加载"""
        data = {
            "name": "测试",
            "steps": [{"id": "S1", "name": "步骤1", "duration_min": 30}],
        }

        with pytest.raises(ConfigLoaderError, match="路径定义缺少必需字段"):
            load_path_definition_from_dict(data)

    def test_load_from_dict_circular_dependency(self):
        """测试从有循环依赖的字典加载"""
        data = {
            "id": "test",
            "name": "测试",
            "steps": [
                {"id": "S1", "name": "步骤1", "duration_min": 30, "requires": ["S2"]},
                {"id": "S2", "name": "步骤2", "duration_min": 30, "requires": ["S1"]},
            ],
        }

        with pytest.raises(ConfigLoaderError, match="路径定义存在循环依赖"):
            load_path_definition_from_dict(data)
