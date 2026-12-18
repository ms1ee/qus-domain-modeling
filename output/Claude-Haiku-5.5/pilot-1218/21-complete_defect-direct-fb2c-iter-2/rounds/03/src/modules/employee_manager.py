"""Employee list import, statistics, preview and query."""

import os
import re

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee file cannot be imported."""


def department_of(employee_id):
    """Department is the first two digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list used for the lottery."""

    REQUIRED_FIELD_COUNT = 4
    HEADER_NAMES = ("name", "姓名")
    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee list file. Returns the number of employees imported.

        The file must contain: name, employee ID, participation points (integer),
        and length of employment in months (integer). Any error terminates the
        import, leaves the previously loaded data unchanged and raises
        EmployeeImportError with a Chinese message.
        """
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            content = self._file_utils.read_text(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件（{exc}），导入已终止。") from exc
        employees = self.parse_content(content)
        self._employees = employees
        return len(employees)

    def parse_content(self, content):
        """Parse CSV/text content into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        first_line = True

        for line_no, raw in enumerate(content.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue

            fields = [field.strip() for field in re.split(r"[,\t;]", line)]

            if first_line:
                first_line = False
                if fields and fields[0].lower() in self.HEADER_NAMES:
                    continue  # optional header row

            if len(fields) != self.REQUIRED_FIELD_COUNT:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含姓名、工号、参与积分、工龄共"
                    f"{self.REQUIRED_FIELD_COUNT}个字段，实际为{len(fields)}个字段。导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields

            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：姓名。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：工号。导入已终止。")
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：参与积分。导入已终止。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少必填字段：工龄。导入已终止。")

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号至少需要2位以用于解析部门。导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{employee_id}。导入已终止。")

            try:
                score = int(score_text)
            except ValueError as exc:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分格式错误：必须为整数。导入已终止。"
                ) from exc
            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。导入已终止。")

            try:
                tenure = int(tenure_text)
            except ValueError as exc:
                raise EmployeeImportError(
                    f"第{line_no}行工龄格式错误：必须为整数（月）。导入已终止。"
                ) from exc
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行工龄不能为负数。导入已终止。")

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return employees

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    def get_employees(self):
        """Return a shallow copy of the loaded employee list."""
        return list(self._employees)

    def has_employees(self):
        return bool(self._employees)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def department_counts(self):
        counts = {}
        for employee in self._employees:
            dept = department_of(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        return counts

    def print_statistics(self):
        """Print total headcount, department ratios and points distribution."""
        if not self._employees:
            print("暂无员工数据，请先导入员工名单。")
            return

        total = len(self._employees)
        print("\n========== Employee Statistics ==========")
        print(f"Total employees: {total}")

        print("Department headcount ratio:")
        counts = self.department_counts()
        for dept in sorted(counts):
            ratio = counts[dept] / total * 100
            print(f"  Dept {dept}: {counts[dept]} ({ratio:.2f}%)")

        scores = [employee["score"] for employee in self._employees]
        print("Participation points distribution:")
        print(f"  Maximum: {max(scores)}")
        print(f"  Minimum: {min(scores)}")
        print(f"  Average: {sum(scores) / total:.2f}")
        print("=========================================\n")

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def print_preview(self, descending=False):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("暂无员工数据，请先导入员工名单。")
            return

        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        top = ordered[: self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\nTop {len(top)} records sorted by tenure ({order_text}):")
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Points':<10}{'Tenure(months)':<15}")
        for index, employee in enumerate(top, start=1):
            print(
                f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                f"{employee['score']:<10}{employee['tenure']:<15}"
            )
        print()

    def query_by_id(self, employee_id):
        """Return a copy of the employee record with the given ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
