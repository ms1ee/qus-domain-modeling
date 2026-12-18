"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or malformed."""


class EmployeeManager:
    """Holds the employee list and provides management operations."""

    HEADER_NAMES = ("name", "姓名")
    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.source_file = None

    # ------------------------------------------------------------------ import
    def import_file(self, path, file_utils=None):
        """Import a CSV/text employee file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Raises EmployeeImportError (message in Chinese) on failure.
        """
        utils = file_utils or FileUtils()
        try:
            text = utils.read_text(path)
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        return employees

    def parse_text(self, text):
        """Parse raw text into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        header_checked = False

        for lineno, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)
            if not header_checked:
                header_checked = True
                if fields and fields[0].strip().lower() in self.HEADER_NAMES:
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：每条记录必须包含4个字段"
                    "（姓名、工号、参与积分、任职月数），当前为"
                    f"{len(fields)}个字段。"
                )

            name, emp_id, score_text, tenure_text = [f.strip() for f in fields]

            if not name:
                raise EmployeeImportError(f"第{lineno}行格式错误：缺少姓名字段。")
            if not emp_id:
                raise EmployeeImportError(f"第{lineno}行格式错误：缺少工号字段。")
            if len(emp_id) < 2 or not emp_id.isalnum():
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：工号 '{emp_id}' 无效（至少2位字母或数字）。"
                )
            if not score_text:
                raise EmployeeImportError(f"第{lineno}行格式错误：缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行格式错误：缺少任职月数字段。")

            score = self._parse_non_negative_int(score_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "任职月数")

            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行错误：工号 '{emp_id}' 重复。")
            seen_ids.add(emp_id)

            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return line.split(",")
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, lineno, label):
        try:
            value = int(text)
        except ValueError as exc:
            raise EmployeeImportError(
                f"第{lineno}行格式错误：{label} '{text}' 不是整数。"
            ) from exc
        if value < 0:
            raise EmployeeImportError(f"第{lineno}行格式错误：{label} 不能为负数。")
        return value

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id):
        """Department is the first 2 digits/characters of the employee ID."""
        return str(employee_id)[:2]

    def department_counts(self):
        counts = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        return dict(sorted(counts.items()))

    def points_stats(self):
        if not self.employees:
            return None
        scores = [e["score"] for e in self.employees]
        return {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / len(scores),
        }

    def summary_lines(self):
        """Return summary statistics as a list of text lines."""
        if not self.employees:
            return ["No employee data loaded."]
        total = len(self.employees)
        lines = [f"Total employees: {total}", "", "Department headcount ratios:"]
        for dept, count in self.department_counts().items():
            lines.append(f"  Department {dept}: {count} ({count / total:.1%})")
        stats = self.points_stats()
        lines.append("")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['max']}")
        lines.append(f"  Minimum: {stats['min']}")
        lines.append(f"  Average: {stats['avg']:.2f}")
        return lines

    def print_summary(self):
        for line in self.summary_lines():
            print(line)

    # ----------------------------------------------------------- preview/query
    def preview(self, ascending=True):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def find_by_id(self, employee_id):
        """Precise lookup by employee ID; returns the record or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
