"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_KEYWORDS = {
    "name", "employee_id", "employeeid", "score", "points", "tenure", "months",
    "姓名", "工号", "员工编号", "积分", "参与积分", "工龄", "入职月数",
}


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    # ----- Import -----
    def import_file(self, path):
        """Import an employee list file (CSV/text). Raises EmployeeImportError on failure."""
        try:
            lines = self.file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError("导入失败：文件不存在 -> " + str(path))
        except ValueError as exc:
            raise EmployeeImportError("导入失败：" + str(exc))
        self.employees = self.parse_lines(lines)
        return self.employees

    @classmethod
    def parse_lines(cls, lines):
        """Parse raw text lines into employee records."""
        records = []
        seen_ids = set()
        first_data_line = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = cls._split_fields(line)
            if first_data_line:
                first_data_line = False
                if any(field.lower() in HEADER_KEYWORDS for field in fields):
                    continue  # optional header row
            if len(fields) != 4 or any(not field for field in fields):
                raise EmployeeImportError(
                    "导入失败：第{}行格式错误，每行必须包含姓名、工号、参与积分、工龄四个字段且不能缺失。".format(lineno)
                )
            name, emp_id, score_text, tenure_text = fields
            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeImportError(
                    "导入失败：第{}行工号格式错误，工号前两位必须为数字（用于识别部门）。".format(lineno)
                )
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError("导入失败：第{}行参与积分必须为整数。".format(lineno))
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError("导入失败：第{}行工龄必须为整数（月数）。".format(lineno))
            if score < 0 or tenure < 0:
                raise EmployeeImportError("导入失败：第{}行参与积分和工龄不能为负数。".format(lineno))
            if emp_id in seen_ids:
                raise EmployeeImportError("导入失败：第{}行工号重复 -> {}".format(lineno, emp_id))
            seen_ids.add(emp_id)
            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        if not records:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")
        return records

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

    # ----- Statistics -----
    def get_statistics(self):
        """Return statistics as a dict: total, departments, points."""
        total = len(self.employees)
        dept_counts = Counter(emp["employee_id"][:2] for emp in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        } if total else {}
        if total:
            scores = [emp["score"] for emp in self.employees]
            points = {"max": max(scores), "min": min(scores), "avg": sum(scores) / total}
        else:
            points = {"max": None, "min": None, "avg": None}
        return {"total": total, "departments": departments, "points": points}

    def format_statistics(self):
        """Return a human-readable statistics summary."""
        stats = self.get_statistics()
        lines = ["========== 员工名单统计 ==========",
                 "员工总数：{}".format(stats["total"])]
        if stats["total"] == 0:
            lines.append("暂无员工数据。")
            return "\n".join(lines)
        lines.append("部门人数占比（部门取工号前两位）：")
        for dept, info in stats["departments"].items():
            lines.append("  部门 {}：{} 人（{:.2f}%）".format(dept, info["count"], info["ratio"] * 100))
        points = stats["points"]
        lines.append("参与积分分布：")
        lines.append("  最大值：{}".format(points["max"]))
        lines.append("  最小值：{}".format(points["min"]))
        lines.append("  平均值：{:.2f}".format(points["avg"]))
        return "\n".join(lines)

    # ----- Preview and query -----
    def preview_by_tenure(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(
            self.employees,
            key=lambda emp: (emp["tenure"], emp["employee_id"]),
            reverse=not ascending,
        )
        return ordered[:self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def format_employee_table(employees):
        """Format employee records as a text table."""
        header = "{:<6}{:<16}{:<14}{:<8}{:<10}{:<12}".format(
            "No.", "Name", "Employee ID", "Dept", "Points", "Tenure(m)")
        lines = [header]
        for index, emp in enumerate(employees, start=1):
            lines.append("{:<6}{:<16}{:<14}{:<8}{:<10}{:<12}".format(
                index, emp["name"], emp["employee_id"], emp["employee_id"][:2],
                emp["score"], emp["tenure"]))
        return "\n".join(lines)
