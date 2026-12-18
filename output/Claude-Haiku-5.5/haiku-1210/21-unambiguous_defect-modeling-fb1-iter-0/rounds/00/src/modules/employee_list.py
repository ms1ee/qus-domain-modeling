"""Employee list management: import, statistics, preview and query."""

from datetime import datetime

from utils.file_utils import EmployeeFileError, FileUtils
from utils.stats_utils import mean


class EmployeeList:
    """Holds the imported employee records."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.source_file = None
        self.imported_at = None
        self.employees = []

    def import_file(self, path):
        """Import a file; on error the existing list is left untouched.

        Returns the total number of imported employees.
        Raises EmployeeFileError with a Chinese message on failure.
        """
        records = self._file_utils.read_employee_file(path)
        self.employees = records
        self.source_file = path
        self.imported_at = datetime.now()
        return self.total_count

    @property
    def total_count(self):
        return len(self.employees)

    @staticmethod
    def department_code(employee_id):
        return employee_id[:2]

    def department_stats(self):
        """Returns {code: {"headcount": int, "proportion": float}} sorted by code."""
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        total = self.total_count
        return {
            code: {"headcount": count, "proportion": count / total}
            for code, count in sorted(counts.items())
        }

    def points_stats(self):
        """Returns max/min/average of participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "avg": 0.0}
        points = [employee["score"] for employee in self.employees]
        return {"max": max(points), "min": min(points), "avg": mean(points)}

    def summary_lines(self):
        """Chinese summary statistics text, one entry per line."""
        if not self.employees:
            return ["名单为空，请先导入员工名单。"]
        lines = [
            "=== 员工名单统计摘要 ===",
            f"数据来源: {self.source_file}",
            f"导入时间: {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"总人数: {self.total_count}",
            "部门人数占比（部门编码 = 员工编号前两位）:",
        ]
        for code, info in self.department_stats().items():
            lines.append(f"  部门 {code}: {info['headcount']} 人 ({info['proportion']:.2%})")
        stats = self.points_stats()
        lines.append(f"参与积分 - 最大值: {stats['max']}, 最小值: {stats['min']}, "
                     f"平均值: {stats['avg']:.2f}")
        return lines

    def preview(self, descending=False):
        """Top records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def preview_lines(self, descending=False):
        order_text = "降序" if descending else "升序"
        rows = self.preview(descending)
        lines = [f"=== 工龄排序预览（{order_text}，前 {self.PREVIEW_SIZE} 条）==="]
        if not rows:
            lines.append("名单为空。")
            return lines
        lines.append("序号 | 姓名 | 员工编号 | 部门 | 参与积分 | 工龄(月)")
        for index, employee in enumerate(rows, start=1):
            lines.append(
                f"{index} | {employee['name']} | {employee['employee_id']} | "
                f"{self.department_code(employee['employee_id'])} | "
                f"{employee['score']} | {employee['tenure']}")
        return lines

    def query(self, employee_id):
        """Exact match on employee ID; returns the employee dict or None."""
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
