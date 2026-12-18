"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


class EmployeeManager:
    """Manages the loaded employee list."""

    PREVIEW_SIZE = 10
    REQUIRED_FIELDS = ("name", "employee_id", "participation points", "length of employment")

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number imported.

        On any format error the import is terminated and nothing is loaded.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError("文件不存在，请检查文件路径。")
        except (OSError, ValueError):
            raise EmployeeImportError("无法读取文件，请检查文件编码与权限。")

        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw text lines into employee dicts. Raises EmployeeImportError."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue

            delimiter = "\t" if "\t" in line else ","
            fields = [field.strip() for field in line.split(delimiter)]

            if first_record:
                first_record = False
                if fields and fields[0].lower() in ("name", "姓名"):
                    continue  # header line

            if len(fields) < 4 or any(field == "" for field in fields[:4]):
                raise EmployeeImportError(
                    f"第{line_no}行数据缺失字段（需要：姓名、工号、参与积分、工龄），导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式不正确（应包含4个字段），导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{line_no}行工号格式不正确（工号至少需要2位），导入已终止。"
                )

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分必须为整数，导入已终止。"
                )
            if score < 0:
                raise EmployeeImportError(
                    f"第{line_no}行参与积分不能为负数，导入已终止。"
                )

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(
                    f"第{line_no}行工龄（月数）必须为整数，导入已终止。"
                )
            if tenure < 0:
                raise EmployeeImportError(
                    f"第{line_no}行工龄（月数）不能为负数，导入已终止。"
                )

            if employee_id in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行工号 {employee_id} 重复，导入已终止。"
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

    # ------------------------------------------------------------------ #
    # Access
    # ------------------------------------------------------------------ #
    def get_employees(self):
        return list(self._employees)

    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def department_of(employee_id):
        return str(employee_id)[:2]

    def get_statistics(self):
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "department_ratios": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self._employees)
        ratios = {dept: count / total for dept, count in sorted(counts.items())}
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "department_ratios": ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        if stats["total"] == 0:
            print("No employee data available.")
            return
        print("\n----- Employee Statistics -----")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (by first 2 digits of employee ID):")
        for dept, ratio in stats["department_ratios"].items():
            print(f"  Department {dept}: {ratio * 100:.2f}%")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print()

    # ------------------------------------------------------------------ #
    # Preview
    # ------------------------------------------------------------------ #
    def preview(self, descending=False):
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:self.PREVIEW_SIZE]]

    def print_preview(self, descending=False):
        if not self._employees:
            print("No employee data available.")
            return
        order = "descending" if descending else "ascending"
        rows = self.preview(descending=descending)
        print(f"\nTop {len(rows)} records sorted by length of employment ({order}):")
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Points':<10}{'Tenure(months)':<15}")
        for index, employee in enumerate(rows, start=1):
            print(f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                  f"{employee['score']:<10}{employee['tenure']:<15}")
        print()
