"""Employee list management: import, validation, statistics, preview and query."""

import csv
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file cannot be imported."""


class EmployeeManager:
    """Manages the employee list."""

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = ("name", "姓名")

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def load_from_file(self, path):
        """Import employees from a CSV/text file. Terminates with EmployeeImportError on failure."""
        try:
            lines = self.file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"导入失败：{exc}") from exc
        employees = self.parse_lines(lines)
        self.employees = employees
        return employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dictionaries with validation."""
        rows = []
        for lineno, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            if "," in line:
                fields = [f.strip() for f in next(csv.reader([line]))]
            elif "\t" in line:
                fields = [f.strip() for f in line.split("\t")]
            else:
                fields = line.split()
            rows.append((lineno, fields))

        if not rows:
            raise EmployeeImportError("导入失败：文件内容为空。")

        # Skip an optional header row
        if rows[0][1] and rows[0][1][0].lower() in self.HEADER_KEYWORDS:
            rows = rows[1:]
        if not rows:
            raise EmployeeImportError("导入失败：文件中没有员工记录。")

        employees = []
        seen_ids = set()
        for lineno, fields in rows:
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"导入失败：第{lineno}行缺少字段（需要：姓名、工号、参与积分、工龄（月））。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"导入失败：第{lineno}行格式错误，应只包含4个字段，实际为{len(fields)}个。"
                )
            name, emp_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"导入失败：第{lineno}行姓名为空。")
            if not emp_id:
                raise EmployeeImportError(f"导入失败：第{lineno}行工号为空。")
            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeImportError(
                    f"导入失败：第{lineno}行工号格式错误，工号前两位必须为数字。"
                )
            if not points_text:
                raise EmployeeImportError(f"导入失败：第{lineno}行参与积分缺失。")
            if not tenure_text:
                raise EmployeeImportError(f"导入失败：第{lineno}行工龄（月）缺失。")
            try:
                score = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"导入失败：第{lineno}行参与积分必须为整数。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"导入失败：第{lineno}行工龄（月）必须为整数。")
            if score < 0 or tenure < 0:
                raise EmployeeImportError(f"导入失败：第{lineno}行积分或工龄不能为负数。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"导入失败：第{lineno}行工号 {emp_id} 重复。")
            seen_ids.add(emp_id)
            employees.append(
                {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}
            )
        return employees

    # -------------------------------------------------------------- statistics
    @staticmethod
    def get_department(employee):
        """Department is parsed from the first 2 digits of the employee ID."""
        return employee["employee_id"][:2]

    def statistics(self, employees=None):
        """Return summary statistics for the employee list."""
        emps = self.employees if employees is None else employees
        total = len(emps)
        dept_counts = Counter(self.get_department(e) for e in emps)
        dept_ratios = {
            d: (c / total) for d, c in sorted(dept_counts.items())
        } if total else {}
        scores = [e["score"] for e in emps]
        if scores:
            score_stats = {
                "max": max(scores),
                "min": min(scores),
                "avg": sum(scores) / len(scores),
            }
        else:
            score_stats = {"max": 0, "min": 0, "avg": 0.0}
        return {
            "total": total,
            "dept_counts": dict(sorted(dept_counts.items())),
            "dept_ratios": dept_ratios,
            "score_stats": score_stats,
        }

    def format_statistics(self, employees=None):
        """Return a readable text summary of the employee list."""
        stats = self.statistics(employees)
        lines = [f"员工总人数：{stats['total']}", "部门人数占比："]
        if not stats["dept_ratios"]:
            lines.append("  （无数据）")
        for dept, ratio in stats["dept_ratios"].items():
            count = stats["dept_counts"][dept]
            lines.append(f"  部门 {dept}：{count} 人，占比 {ratio * 100:.2f}%")
        sc = stats["score_stats"]
        lines.append("参与积分分布：")
        lines.append(f"  最大值：{sc['max']}")
        lines.append(f"  最小值：{sc['min']}")
        lines.append(f"  平均值：{sc['avg']:.2f}")
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, employees=None, descending=False):
        """Return the top 10 records sorted by length of employment."""
        emps = self.employees if employees is None else employees
        ordered = sorted(emps, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def format_preview(self, employees=None, descending=False):
        """Return a formatted preview table."""
        records = self.preview(employees, descending)
        order_text = "降序" if descending else "升序"
        if not records:
            return "暂无员工数据。"
        lines = [f"工龄（月）{order_text}前 {len(records)} 条记录："]
        lines.append(f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<8}")
        for i, e in enumerate(records, 1):
            lines.append(
                f"{i:<6}{e['name']:<12}{e['employee_id']:<12}"
                f"{self.get_department(e):<6}{e['score']:<8}{e['tenure']:<8}"
            )
        return "\n".join(lines)

    def find_by_id(self, employee_id, employees=None):
        """Return the employee with the exact ID, or None."""
        emps = self.employees if employees is None else employees
        for e in emps:
            if e["employee_id"] == employee_id:
                return e
        return None
