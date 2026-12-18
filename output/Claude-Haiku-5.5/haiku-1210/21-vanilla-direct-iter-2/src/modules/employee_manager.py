"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils


HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported."""


class EmployeeManager:
    """Manages the employee list loaded from a CSV/text file."""

    PREVIEW_LIMIT = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    def __len__(self):
        return len(self._employees)

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return [dict(emp) for emp in self._employees]

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import employees from a CSV/text file.

        Each record: name, employee ID, participation points (integer),
        length of employment in months (integer). Fields may be separated by
        commas (Chinese or English), tabs or whitespace. An optional header
        line (name / 姓名) is skipped.

        The existing list is replaced only if the whole file is valid.
        Returns the number of imported records.
        Raises EmployeeImportError with a Chinese message on failure.
        """
        lines = self._file_utils.read_lines(path)
        employees = []
        seen_ids = set()
        is_first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            parts = self._split_line(line)
            if is_first_record:
                is_first_record = False
                if parts and parts[0].lower() in HEADER_NAMES:
                    continue
            employee = self._parse_record(parts, line_no)
            if employee["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"导入失败：第{line_no}行员工编号 {employee['employee_id']} 重复。"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录。")

        self._employees = employees
        return len(employees)

    @staticmethod
    def _split_line(line):
        normalized = line.replace("，", ",")
        if "," in normalized:
            parts = normalized.split(",")
        elif "\t" in normalized:
            parts = normalized.split("\t")
        else:
            parts = normalized.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _parse_record(parts, line_no):
        if len(parts) < 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行字段缺失（需要4个字段：姓名、员工编号、"
                f"参与积分、在职月数，当前为{len(parts)}个字段）。"
            )
        if len(parts) > 4:
            raise EmployeeImportError(
                f"导入失败：第{line_no}行字段格式错误（字段数量应为4个，当前为{len(parts)}个）。"
            )

        name, emp_id, score_text, tenure_text = parts
        if not name:
            raise EmployeeImportError(f"导入失败：第{line_no}行姓名字段缺失。")
        if not emp_id:
            raise EmployeeImportError(f"导入失败：第{line_no}行员工编号字段缺失。")
        if not score_text:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分字段缺失。")
        if not tenure_text:
            raise EmployeeImportError(f"导入失败：第{line_no}行在职月数字段缺失。")

        if not (emp_id.isdigit() and len(emp_id) >= 2):
            raise EmployeeImportError(
                f"导入失败：第{line_no}行员工编号格式错误（应为至少两位数字）。"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分必须为整数。")
        if score < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行参与积分不能为负数。")

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(f"导入失败：第{line_no}行在职月数必须为整数。")
        if tenure < 0:
            raise EmployeeImportError(f"导入失败：第{line_no}行在职月数不能为负数。")

        return {
            "name": name,
            "employee_id": emp_id,
            "score": score,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def get_department(employee_id):
        """Department is parsed from the first 2 digits of the employee ID."""
        return employee_id[:2]

    def get_statistics(self):
        """Return summary statistics as a dict, or {} if no data is loaded."""
        if not self._employees:
            return {}
        total = len(self._employees)
        dept_counts = {}
        for emp in self._employees:
            dept = self.get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        if not stats:
            print("No employee data loaded.")
            return
        print("\n=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, info in stats["departments"].items():
            print(f"  Department {dept}: {info['count']} ({info['ratio']:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, ascending=True, limit=None):
        """Return top records sorted by length of employment."""
        size = limit if limit is not None else self.PREVIEW_LIMIT
        ordered = sorted(self._employees, key=lambda emp: emp["tenure"], reverse=not ascending)
        return [dict(emp) for emp in ordered[:size]]

    def print_preview(self, ascending=True):
        if not self._employees:
            print("No employee data loaded.")
            return
        order = "ascending" if ascending else "descending"
        print(f"\n=== Preview: top 10 by tenure ({order}) ===")
        for index, emp in enumerate(self.preview(ascending), start=1):
            print(
                f"{index:>2}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
            )

    def find_by_id(self, employee_id):
        """Return a copy of the employee with the exact ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == employee_id:
                return dict(emp)
        return None
