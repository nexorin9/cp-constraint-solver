"""SQLite 数据读取适配器 - 从 SQLite 数据库读取路径定义和执行记录"""

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Optional, Union

from ..models import (
    PathDefinition,
    PathStep,
    PathConstraint,
    PatientExecution,
    StepExecution,
)


class DbAdapterError(Exception):
    """数据库适配器错误"""
    pass


@contextmanager
def connect_db(db_path: Union[str, Path]):
    """SQLite 数据库连接上下文管理器

    Args:
        db_path: 数据库文件路径

    Yields:
        sqlite3.Connection: 数据库连接

    Raises:
        DbAdapterError: 数据库连接或操作失败
    """
    path = Path(db_path)
    if not path.exists():
        raise DbAdapterError(f"数据库文件不存在: {db_path}")

    conn = None
    try:
        conn = sqlite3.connect(db_path)
        conn.row_factory = sqlite3.Row
        yield conn
    except sqlite3.Error as e:
        raise DbAdapterError(f"数据库连接失败: {e}")
    finally:
        if conn:
            conn.close()


def load_pathway_definitions(
    db_path: Union[str, Path],
    pathway_id: Optional[str] = None,
) -> list[PathDefinition]:
    """从 SQLite 数据库读取路径定义

    期望的数据库表结构：

    pathways 表:
        - id: TEXT PRIMARY KEY
        - name: TEXT NOT NULL
        - version: TEXT DEFAULT '1.0'
        - description: TEXT

    pathway_steps 表:
        - id: TEXT PRIMARY KEY
        - pathway_id: TEXT NOT NULL (FK to pathways.id)
        - step_id: TEXT NOT NULL
        - step_name: TEXT NOT NULL
        - duration_min: INTEGER NOT NULL
        - max_start_offset: INTEGER
        - requires: TEXT (JSON array of step_ids)
        - mutex_with: TEXT (JSON array of step_ids)

    pathway_constraints 表:
        - id: TEXT PRIMARY KEY
        - pathway_id: TEXT NOT NULL (FK to pathways.id)
        - constraint_type: TEXT NOT NULL (temporal/mutex/sequential)
        - source_step_id: TEXT NOT NULL
        - target_step_id: TEXT
        - min_gap: INTEGER
        - max_gap: INTEGER
        - description: TEXT

    Args:
        db_path: 数据库文件路径
        pathway_id: 可选的路径ID，用于过滤特定路径

    Returns:
        PathDefinition 对象列表

    Raises:
        DbAdapterError: 数据库读取失败或格式错误
    """
    import json

    try:
        with connect_db(db_path) as conn:
            cursor = conn.cursor()

            # 查询路径定义
            if pathway_id:
                cursor.execute(
                    "SELECT * FROM pathways WHERE id = ?",
                    (pathway_id,)
                )
            else:
                cursor.execute("SELECT * FROM pathways")

            pathway_rows = cursor.fetchall()

            if not pathway_rows:
                return []

            definitions = []
            for pw_row in pathway_rows:
                pw_id = pw_row['id']

                # 查询步骤
                cursor.execute(
                    "SELECT * FROM pathway_steps WHERE pathway_id = ?",
                    (pw_id,)
                )
                step_rows = cursor.fetchall()

                steps = []
                for step_row in step_rows:
                    requires = []
                    mutex_with = []

                    if step_row['requires']:
                        try:
                            requires = json.loads(step_row['requires'])
                        except json.JSONDecodeError:
                            requires = []

                    if step_row['mutex_with']:
                        try:
                            mutex_with = json.loads(step_row['mutex_with'])
                        except json.JSONDecodeError:
                            mutex_with = []

                    step = PathStep(
                        id=step_row['step_id'],
                        name=step_row['step_name'],
                        duration_min=step_row['duration_min'],
                        max_start_offset=step_row['max_start_offset'],
                        requires=requires,
                        mutex_with=mutex_with,
                    )
                    steps.append(step)

                # 查询约束
                cursor.execute(
                    "SELECT * FROM pathway_constraints WHERE pathway_id = ?",
                    (pw_id,)
                )
                constraint_rows = cursor.fetchall()

                constraints = []
                for constraint_row in constraint_rows:
                    constraint = PathConstraint(
                        type=constraint_row['constraint_type'],
                        source_step_id=constraint_row['source_step_id'],
                        target_step_id=constraint_row['target_step_id'],
                        min_gap=constraint_row['min_gap'],
                        max_gap=constraint_row['max_gap'],
                        description=constraint_row['description'],
                    )
                    constraints.append(constraint)

                definition = PathDefinition(
                    id=pw_row['id'],
                    name=pw_row['name'],
                    version=pw_row['version'] or '1.0',
                    steps=steps,
                    constraints=constraints,
                    description=pw_row['description'],
                )
                definitions.append(definition)

            return definitions

    except sqlite3.Error as e:
        raise DbAdapterError(f"读取路径定义失败: {e}")


def load_executions(
    db_path: Union[str, Path],
    pathway_id: Optional[str] = None,
    patient_id: Optional[str] = None,
) -> list[PatientExecution]:
    """从 SQLite 数据库读取患者路径执行记录

    期望的数据库表结构：

    patient_executions 表:
        - patient_id: TEXT NOT NULL
        - pathway_id: TEXT NOT NULL
        - pathway_version: TEXT DEFAULT '1.0'
        - start_time: TEXT (ISO datetime)
        - end_time: TEXT (ISO datetime)
        - PRIMARY KEY (patient_id, pathway_id)

    step_executions 表:
        - id: INTEGER PRIMARY KEY AUTOINCREMENT
        - patient_id: TEXT NOT NULL
        - pathway_id: TEXT NOT NULL
        - step_id: TEXT NOT NULL
        - planned_start: TEXT (ISO datetime)
        - planned_end: TEXT (ISO datetime)
        - actual_start: TEXT (ISO datetime)
        - actual_end: TEXT (ISO datetime)
        - completed: INTEGER (0/1)
        - skipped: INTEGER (0/1)

    Args:
        db_path: 数据库文件路径
        pathway_id: 可选的路径ID，用于过滤特定路径
        patient_id: 可选的患者ID，用于过滤特定患者

    Returns:
        PatientExecution 对象列表

    Raises:
        DbAdapterError: 数据库读取失败或格式错误
    """
    try:
        with connect_db(db_path) as conn:
            cursor = conn.cursor()

            # 构建查询条件
            conditions = []
            params = []

            if pathway_id:
                conditions.append("pathway_id = ?")
                params.append(pathway_id)

            if patient_id:
                conditions.append("patient_id = ?")
                params.append(patient_id)

            where_clause = " AND ".join(conditions) if conditions else "1=1"

            # 查询患者执行记录
            cursor.execute(
                f"SELECT * FROM patient_executions WHERE {where_clause}",
                params
            )
            execution_rows = cursor.fetchall()

            if not execution_rows:
                return []

            executions = []
            for exec_row in execution_rows:
                p_id = exec_row['patient_id']
                pw_id = exec_row['pathway_id']

                # 查询步骤执行记录
                cursor.execute(
                    """SELECT * FROM step_executions
                       WHERE patient_id = ? AND pathway_id = ?""",
                    (p_id, pw_id)
                )
                step_rows = cursor.fetchall()

                step_executions = []
                for step_row in step_rows:
                    step_exec = StepExecution(
                        step_id=step_row['step_id'],
                        planned_start=_parse_datetime(step_row['planned_start']),
                        planned_end=_parse_datetime(step_row['planned_end']),
                        actual_start=_parse_datetime(step_row['actual_start']),
                        actual_end=_parse_datetime(step_row['actual_end']),
                        completed=bool(step_row['completed']),
                        skipped=bool(step_row['skipped']),
                    )
                    step_executions.append(step_exec)

                execution = PatientExecution(
                    patient_id=p_id,
                    pathway_id=pw_id,
                    pathway_version=exec_row['pathway_version'] or '1.0',
                    step_executions=step_executions,
                    start_time=_parse_datetime(exec_row['start_time']),
                    end_time=_parse_datetime(exec_row['end_time']),
                )
                executions.append(execution)

            # 按患者ID排序
            executions.sort(key=lambda x: x.patient_id)
            return executions

    except sqlite3.Error as e:
        raise DbAdapterError(f"读取执行记录失败: {e}")


def _parse_datetime(value: Optional[str]) -> Optional[datetime]:
    """解析日期时间字符串（支持 SQLite 的 ISO 格式）"""
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        # 尝试其他常见格式
        for fmt in ['%Y-%m-%d %H:%M:%S', '%Y/%m/%d %H:%M:%S', '%Y-%m-%d', '%Y/%m/%d']:
            try:
                return datetime.strptime(value, fmt)
            except ValueError:
                continue
        return None


def create_schema(db_path: Union[str, Path]) -> None:
    """创建数据库表结构（用于测试或初始化）

    Args:
        db_path: 数据库文件路径

    Raises:
        DbAdapterError: 表创建失败
    """
    schema = """
    -- 路径定义表
    CREATE TABLE IF NOT EXISTS pathways (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        version TEXT DEFAULT '1.0',
        description TEXT
    );

    -- 路径步骤表
    CREATE TABLE IF NOT EXISTS pathway_steps (
        id TEXT PRIMARY KEY,
        pathway_id TEXT NOT NULL,
        step_id TEXT NOT NULL,
        step_name TEXT NOT NULL,
        duration_min INTEGER NOT NULL,
        max_start_offset INTEGER,
        requires TEXT,
        mutex_with TEXT,
        FOREIGN KEY (pathway_id) REFERENCES pathways(id)
    );

    -- 路径约束表
    CREATE TABLE IF NOT EXISTS pathway_constraints (
        id TEXT PRIMARY KEY,
        pathway_id TEXT NOT NULL,
        constraint_type TEXT NOT NULL,
        source_step_id TEXT NOT NULL,
        target_step_id TEXT,
        min_gap INTEGER,
        max_gap INTEGER,
        description TEXT,
        FOREIGN KEY (pathway_id) REFERENCES pathways(id)
    );

    -- 患者执行记录表
    CREATE TABLE IF NOT EXISTS patient_executions (
        patient_id TEXT NOT NULL,
        pathway_id TEXT NOT NULL,
        pathway_version TEXT DEFAULT '1.0',
        start_time TEXT,
        end_time TEXT,
        PRIMARY KEY (patient_id, pathway_id)
    );

    -- 步骤执行记录表
    CREATE TABLE IF NOT EXISTS step_executions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        patient_id TEXT NOT NULL,
        pathway_id TEXT NOT NULL,
        step_id TEXT NOT NULL,
        planned_start TEXT,
        planned_end TEXT,
        actual_start TEXT,
        actual_end TEXT,
        completed INTEGER DEFAULT 0,
        skipped INTEGER DEFAULT 0
    );

    -- 创建索引
    CREATE INDEX IF NOT EXISTS idx_steps_pathway ON pathway_steps(pathway_id);
    CREATE INDEX IF NOT EXISTS idx_constraints_pathway ON pathway_constraints(pathway_id);
    CREATE INDEX IF NOT EXISTS idx_executions_patient ON step_executions(patient_id, pathway_id);
    """

    try:
        with connect_db(db_path) as conn:
            cursor = conn.cursor()
            cursor.executescript(schema)
            conn.commit()
    except sqlite3.Error as e:
        raise DbAdapterError(f"创建数据库表结构失败: {e}")
