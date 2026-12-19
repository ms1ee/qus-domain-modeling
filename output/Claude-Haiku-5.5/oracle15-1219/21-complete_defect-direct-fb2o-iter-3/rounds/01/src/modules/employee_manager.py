"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils
from utils.helpers import get_department


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_NAMES = {"name", "姓名"}
PREVIEW_SIZE = 10


class EmployeeManager:
    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of imported employees."""
        lines = self._file_utils.read_lines(path)
        self.employees = self.parse_lines(lines)
        return len(self.employees)

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_meaningful = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)
            if first_meaningful:
                first_meaningful = False
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue
            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：每行必须包含姓名、工号、参与积分、工龄（月）共4个字段，"
                    f"当前为{len(fields)}个字段。导入已终止。"
                )
            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。导入已终止。")
            if not emp_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。导入已终止。")
            if len(emp_id) < 2:
                raise EmployeeImportError(f"第{line_no}行工号“{emp_id}”过短，工号至少需要2位。导入已终止。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号“{emp_id}”重复。导入已终止。")
            score = self._parse_non_negative_int(score_text, line_no, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, line_no, "工龄（月）")
            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        if not employees:
            raise EmployeeImportError("名单中没有有效员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        normalized = line.replace("，", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        else:
            parts = normalized.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_non_negative_int(text, line_no, field_name):
        try:
            value = int(text)
        except (TypeError, ValueError):
            raise EmployeeImportError(
                f"第{line_no}行的{field_name}“{text}”格式错误，必须为整数。导入已终止。"
            )
        if value < 0:
            raise EmployeeImportError(f"第{line_no}行的{field_name}不能为负数。导入已终止。")
        return value

    # -------------------------------------------------------------- statistics
    def get_statistics(self):
        total = len(self.employees)
        dept_counts = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            dept: (count, count / total if total else 0.0)
            for dept, count in sorted(dept_counts.items())
        }
        scores = [emp["score"] for emp in self.employees]
        if scores:
            score_max = max(scores)
            score_min = min(scores)
            score_avg = sum(scores) / len(scores)
        else:
            score_max = score_min = score_avg = 0
        return {
            "total": total,
            "departments": departments,
            "score_max": score_max,
            "score_min": score_min,
            "score_avg": score_avg,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        lines = [
            "==== 名单统计 ====",
            f"员工总数: {stats['total']}",
            "部门人数占比（部门取工号前两位）:",
        ]
        for dept, (count, ratio) in stats["departments"].items():
            lines.append(f"  部门 {dept}: {count} 人 ({ratio * 100:.2f}%)")
        lines.append("参与积分分布:")
        lines.append(f"  最大值: {stats['score_max']}")
        lines.append(f"  最小值: {stats['score_min']}")
        lines.append(f"  平均值: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, descending=False):
        """Return up to 10 employees sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[:PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
