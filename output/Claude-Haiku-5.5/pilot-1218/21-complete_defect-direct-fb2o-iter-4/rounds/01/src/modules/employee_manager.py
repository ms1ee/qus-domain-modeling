"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the loaded employee list."""

    HEADER_NAMES = {"name", "姓名"}

    def __init__(self, file_utils=None):
        self.file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        """Import employees from a CSV/TXT file.

        Raises ValueError with a Chinese message if the format is wrong.
        The current list is only replaced when the whole import succeeds.
        """
        lines = self.file_utils.read_lines(path)
        employees = self.parse_lines(lines)
        self.employees = employees
        return employees

    def parse_lines(self, lines):
        """Parse raw text lines into employee dictionaries."""
        employees = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split(line)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise ValueError(
                    f"第{line_no}行格式错误：每行必须包含4个字段"
                    f"（姓名、工号、参与积分、工龄），当前为{len(fields)}个字段。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = fields

            if not name:
                raise ValueError(f"第{line_no}行错误：缺少姓名字段。导入已终止。")
            if not emp_id:
                raise ValueError(f"第{line_no}行错误：缺少工号字段。导入已终止。")
            if not emp_id.isdigit() or len(emp_id) < 2:
                raise ValueError(
                    f"第{line_no}行错误：工号格式不正确，工号应为至少2位数字。导入已终止。"
                )
            if not score_text:
                raise ValueError(f"第{line_no}行错误：缺少参与积分字段。导入已终止。")
            if not tenure_text:
                raise ValueError(f"第{line_no}行错误：缺少工龄字段。导入已终止。")

            try:
                score = int(score_text)
            except ValueError:
                raise ValueError(
                    f"第{line_no}行错误：参与积分必须为整数，当前为“{score_text}”。导入已终止。"
                )
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise ValueError(
                    f"第{line_no}行错误：工龄必须为整数（月），当前为“{tenure_text}”。导入已终止。"
                )
            if score < 0:
                raise ValueError(f"第{line_no}行错误：参与积分不能为负数。导入已终止。")
            if tenure < 0:
                raise ValueError(f"第{line_no}行错误：工龄不能为负数。导入已终止。")

            if emp_id in seen_ids:
                raise ValueError(f"第{line_no}行错误：工号“{emp_id}”重复。导入已终止。")
            seen_ids.add(emp_id)

            employees.append(
                {
                    "name": name,
                    "employee_id": emp_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise ValueError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _split(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    # -------------------------------------------------------------- statistics
    def compute_statistics(self, employees=None):
        """Return total count, department ratios and points statistics."""
        records = self.employees if employees is None else employees
        total = len(records)
        if total == 0:
            return {"total": 0, "departments": {}, "score": None}

        counts = {}
        for emp in records:
            dept = emp["employee_id"][:2]
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: (count, count / total) for dept, count in sorted(counts.items())
        }

        scores = [emp["score"] for emp in records]
        score = {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "score": score}

    def format_statistics(self, stats):
        """Format statistics as human-readable text."""
        if stats["total"] == 0:
            return "No employee data available."
        lines = [f"Total employees: {stats['total']}", "Department headcount ratios:"]
        for dept, (count, ratio) in stats["departments"].items():
            lines.append(f"  Dept {dept}: {count} ({ratio * 100:.2f}%)")
        score = stats["score"]
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {score['max']}")
        lines.append(f"  Minimum: {score['min']}")
        lines.append(f"  Average: {score['avg']:.2f}")
        return "\n".join(lines)

    # ----------------------------------------------------------------- preview
    def preview(self, ascending=True, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=not ascending)
        return ordered[:limit]

    def query_by_id(self, employee_id):
        """Return the employee with the exact ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    @staticmethod
    def format_records(records):
        """Format a list of employee records as a text table."""
        if not records:
            return "No records to display."
        lines = [f"{'No.':>4}  {'Name':<12} {'ID':<10} {'Dept':<6} {'Points':>8} {'Tenure(mo)':>11}"]
        for index, emp in enumerate(records, start=1):
            lines.append(
                f"{index:>4}  {emp['name']:<12} {emp['employee_id']:<10} "
                f"{emp['employee_id'][:2]:<6} {emp['score']:>8} {emp['tenure']:>11}"
            )
        return "\n".join(lines)
