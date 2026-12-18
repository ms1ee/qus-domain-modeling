"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class ImportFormatError(Exception):
    """Raised when an employee file cannot be imported."""


class EmployeeManager:
    """Manages the employee list used for the lottery."""

    HEADER_KEYWORDS = {
        "name", "employee_id", "employee id", "id", "points", "score",
        "tenure", "months", "姓名", "工号", "员工编号", "积分", "工龄",
    }
    PREVIEW_SIZE = 10

    def __init__(self, file_utils: FileUtils = None):
        self.employees = []
        self._file_utils = file_utils or FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> list:
        """Import employees from a CSV/text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer). Fields may be
        separated by commas, tabs or whitespace. An optional header line is
        skipped automatically.
        """
        lines = self._file_utils.read_lines(path)
        employees = []
        seen_ids = set()
        first_record = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue
            employee = self._parse_record(fields, lineno)
            if employee["employee_id"] in seen_ids:
                raise ImportFormatError(
                    f"第{lineno}行：工号 {employee['employee_id']} 重复"
                )
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise ImportFormatError("文件中没有有效的员工记录")

        self.employees = employees
        return employees

    @staticmethod
    def _split_fields(line: str) -> list:
        if "," in line:
            return [part.strip() for part in line.split(",")]
        if "\t" in line:
            return [part.strip() for part in line.split("\t")]
        return line.split()

    def _is_header(self, fields: list) -> bool:
        lowered = [field.lower() for field in fields]
        return any(field in self.HEADER_KEYWORDS for field in lowered)

    @staticmethod
    def _parse_record(fields: list, lineno: int) -> dict:
        if len(fields) < 4:
            raise ImportFormatError(
                f"第{lineno}行格式错误：字段缺失（需要：姓名、工号、积分、工龄）"
            )
        if len(fields) > 4:
            raise ImportFormatError(
                f"第{lineno}行格式错误：字段数量过多（应为4个字段）"
            )
        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise ImportFormatError(f"第{lineno}行格式错误：姓名字段缺失")
        if not employee_id:
            raise ImportFormatError(f"第{lineno}行格式错误：工号字段缺失")
        if not points_text:
            raise ImportFormatError(f"第{lineno}行格式错误：积分字段缺失")
        if not tenure_text:
            raise ImportFormatError(f"第{lineno}行格式错误：工龄字段缺失")
        try:
            points = int(points_text)
        except ValueError:
            raise ImportFormatError(f"第{lineno}行格式错误：积分必须为整数")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise ImportFormatError(f"第{lineno}行格式错误：工龄必须为整数（月）")
        if points < 0:
            raise ImportFormatError(f"第{lineno}行格式错误：积分不能为负数")
        if tenure < 0:
            raise ImportFormatError(f"第{lineno}行格式错误：工龄不能为负数")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code: the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def statistics(self) -> dict:
        """Compute summary statistics for the loaded employees."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        ratios = {dept: count / total for dept, count in sorted(counts.items())} if total else {}
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(counts.items())),
            "department_ratios": ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_statistics(self) -> None:
        """Print the summary statistics."""
        if not self.employees:
            print("No employee data loaded.")
            return
        stats = self.statistics()
        print("\n=== Employee Statistics ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        for dept, ratio in stats["department_ratios"].items():
            count = stats["department_counts"][dept]
            print(f"  Department {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ------------------------------------------------------- preview and query
    def preview(self, order: str = "asc") -> list:
        """Top 10 records sorted by length of employment."""
        reverse = order.lower() == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, order: str = "asc") -> None:
        """Print the top 10 records sorted by length of employment."""
        if not self.employees:
            print("No employee data loaded.")
            return
        label = "descending" if order.lower() == "desc" else "ascending"
        print(f"\n=== Top {self.PREVIEW_SIZE} by length of employment ({label}) ===")
        self._print_table(self.preview(order))

    def query_by_id(self, employee_id: str):
        """Return the employee with the given ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def print_query(self, employee_id: str) -> None:
        """Print the result of a precise employee query."""
        emp = self.query_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID {employee_id}.")
            return
        self._print_table([emp])

    def _print_table(self, records: list) -> None:
        header = f"{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for emp in records:
            print(
                f"{emp['name']:<16}{str(emp['employee_id']):<14}"
                f"{self.department_of(emp['employee_id']):<6}"
                f"{emp['score']:<8}{emp['tenure']:<10}"
            )
