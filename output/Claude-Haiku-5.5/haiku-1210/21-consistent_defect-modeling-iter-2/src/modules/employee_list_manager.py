"""Employee list import, statistics, preview and query."""

import re
from datetime import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list file cannot be imported."""


class EmployeeListManager:
    """Manages the imported employee list.

    Employee dict keys: "name", "employee_id", "score", "tenure".
    """

    PREVIEW_SIZE = 10
    DELIMITER_PATTERN = re.compile(r"[,;\t]")
    HEADER_NAMES = ("name", "姓名")

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None
        self._file_utils = FileUtils()

    # ----- import ------------------------------------------------------------

    def import_file(self, path):
        """Import an employee list file. Returns the number of employees imported.

        On any format error an EmployeeImportError with a Chinese message is raised
        and the previously loaded list is left unchanged.
        """
        text = self._file_utils.read_text(path)
        employees = self.parse_text(text)
        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.now()
        return len(employees)

    def parse_text(self, text):
        """Parse CSV/text content into employee dicts."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            fields = [f.strip() for f in self.DELIMITER_PATTERN.split(line)]

            if first_record:
                first_record = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # optional header line

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：缺少字段（需要包含姓名、员工编号、"
                    f"参与积分、入职月数四个字段），导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：字段数量超过4个，导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段，导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少员工编号字段，导入已终止。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段，导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少入职月数字段，导入已终止。")

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号格式错误（至少需要2位以确定部门），导入已终止。"
                )

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分必须为整数，导入已终止。"
                ) from None
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行入职月数必须为整数，导入已终止。"
                ) from None

            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数，导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行入职月数不能为负数，导入已终止。")

            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行员工编号 {employee_id} 重复，导入已终止。"
                )
            seen_ids.add(employee_id)

            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return employees

    # ----- statistics --------------------------------------------------------

    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def statistics(self):
        """Return summary statistics for the loaded list."""
        total = len(self.employees)
        if total == 0:
            return {"total": 0, "departments": [], "max": None, "min": None, "average": None}

        counts = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = [
            (code, counts[code], counts[code] / total) for code in sorted(counts)
        ]
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "max": max(scores),
            "min": min(scores),
            "average": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.statistics()
        if stats["total"] == 0:
            print("No employee list loaded.")
            return
        print(f"Total people: {stats['total']}")
        print("Department headcount ratios:")
        for code, count, ratio in stats["departments"]:
            print(f"  Dept {code}: {count} ({ratio:.2%})")
        print(
            f"Participation points - max: {stats['max']}, "
            f"min: {stats['min']}, average: {stats['average']:.2f}"
        )

    # ----- preview and query -------------------------------------------------

    def preview(self, ascending=True):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, ascending=True):
        if not self.employees:
            print("No employee list loaded.")
            return
        order = "ascending" if ascending else "descending"
        print(f"Top {self.PREVIEW_SIZE} records sorted by length of employment ({order}):")
        self._print_table(self.preview(ascending), start_index=1)

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None

    def print_query(self, employee_id):
        emp = self.query(employee_id)
        if emp is None:
            print(f"No employee found with ID {employee_id}.")
            return
        self._print_table([emp], start_index=1)

    def _print_table(self, records, start_index=1):
        print(
            f"{'No.':>4}  {'Name':<16}{'Employee ID':<14}{'Dept':<6}"
            f"{'Points':>8}{'Tenure(m)':>12}"
        )
        for offset, emp in enumerate(records):
            print(
                f"{start_index + offset:>4}  {emp['name']:<16}{emp['employee_id']:<14}"
                f"{self.department_of(emp['employee_id']):<6}"
                f"{emp['score']:>8}{emp['tenure']:>12}"
            )
