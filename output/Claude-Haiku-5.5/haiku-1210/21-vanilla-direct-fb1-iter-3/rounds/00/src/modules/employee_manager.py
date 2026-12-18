"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

REQUIRED_FIELDS_TEXT = "姓名、工号、参与积分、工龄"


class EmployeeImportError(Exception):
    """Raised when the employee file is invalid."""


def _split_fields(line):
    if "," in line:
        parts = line.split(",")
    elif "\t" in line:
        parts = line.split("\t")
    else:
        parts = line.split()
    return [p.strip() for p in parts]


def _is_int(text):
    return re.fullmatch(r"[+-]?\d+", text) is not None


def _is_header(fields):
    if len(fields) < 2:
        return False
    name_head = fields[0].lower()
    id_head = fields[1].lower()
    return name_head in ("name", "姓名") or id_head in ("employee_id", "employee id", "id", "工号")


def parse_employee_lines(lines):
    """Parse raw lines into employee dicts. Raises EmployeeImportError on bad data."""
    employees = []
    seen_ids = set()
    first_record = True
    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line:
            continue
        fields = _split_fields(line)
        if first_record:
            first_record = False
            if _is_header(fields):
                continue
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段缺失（需要包含{REQUIRED_FIELDS_TEXT}）"
            )
        if len(fields) > 4:
            raise EmployeeImportError(f"第{line_no}行格式错误：字段数量超过4个")
        name, emp_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行错误：姓名为空")
        if not emp_id:
            raise EmployeeImportError(f"第{line_no}行错误：工号为空")
        if not re.fullmatch(r"\d{2,}", emp_id):
            raise EmployeeImportError(f"第{line_no}行错误：工号格式不正确（需为至少2位数字）")
        if emp_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行错误：工号 {emp_id} 重复")
        if not _is_int(score_text):
            raise EmployeeImportError(f"第{line_no}行错误：参与积分必须为整数")
        if not _is_int(tenure_text):
            raise EmployeeImportError(f"第{line_no}行错误：工龄必须为整数（月）")
        score = int(score_text)
        tenure = int(tenure_text)
        if score < 0:
            raise EmployeeImportError(f"第{line_no}行错误：参与积分不能为负数")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行错误：工龄不能为负数")
        seen_ids.add(emp_id)
        employees.append({
            "name": name,
            "employee_id": emp_id,
            "score": score,
            "tenure": tenure,
        })
    if not employees:
        raise EmployeeImportError("文件中没有有效的员工记录")
    return employees


def format_employee_line(index, emp):
    """Format one employee record for console output."""
    dept = EmployeeManager.department_of(emp)
    return (f"{index:>3}. {emp['name']} | 工号:{emp['employee_id']} | 部门:{dept} | "
            f"积分:{emp['score']} | 工龄:{emp['tenure']}个月")


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils or FileUtils()
        self.employees = []

    def is_loaded(self):
        return bool(self.employees)

    def import_file(self, path):
        """Import employees from file. Returns True on success."""
        try:
            lines = self.file_utils.read_lines(path)
        except (OSError, ValueError) as e:
            print(f"导入失败：无法读取文件（{e}）")
            return False
        try:
            self.employees = parse_employee_lines(lines)
        except EmployeeImportError as e:
            print(f"导入失败：{e}")
            self.employees = []
            return False
        print(f"成功导入 {len(self.employees)} 名员工。")
        return True

    @staticmethod
    def department_of(emp):
        """Department is derived from the first 2 digits of the employee ID."""
        return emp["employee_id"][:2]

    def get_statistics(self):
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": {}, "score_max": 0, "score_min": 0, "score_avg": 0.0}
        dept_counts = Counter(self.department_of(e) for e in self.employees)
        departments = {
            d: {"count": c, "ratio": c / total} for d, c in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        if not self.is_loaded():
            print("尚未导入员工名单。")
            return
        stats = self.get_statistics()
        print("=== 员工名单统计 ===")
        print(f"员工总数：{stats['total']}")
        print("部门人数及占比：")
        for dept, info in stats["departments"].items():
            print(f"  {dept}部门: {info['count']}人 ({info['ratio'] * 100:.2f}%)")
        print("参与积分分布：")
        print(f"  最大值: {stats['score_max']}")
        print(f"  最小值: {stats['score_min']}")
        print(f"  平均值: {stats['score_avg']:.2f}")

    def preview(self, descending=False):
        """Return top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_LIMIT]

    def print_preview(self, descending=False):
        if not self.is_loaded():
            print("尚未导入员工名单。")
            return
        order = "降序" if descending else "升序"
        print(f"=== 工龄排序预览（{order}，前{self.PREVIEW_LIMIT}条）===")
        for i, emp in enumerate(self.preview(descending), 1):
            print(format_employee_line(i, emp))

    def find_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
