"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils
from utils.stats import mean


HEADER_NAMES = {"name", "姓名"}


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported (message is in Chinese)."""


def department_of(employee_id):
    """Department code is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    @property
    def employees(self):
        """Return a copy of the employee records (dicts with name, employee_id, score, tenure)."""
        return [dict(e) for e in self._employees]

    def import_file(self, path):
        """Import employees from a CSV/text file. Returns the number of employees loaded.

        On any format error, raises EmployeeImportError with a Chinese message and
        keeps the previously loaded list unchanged.
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：文件不存在：{path}，导入已终止。")
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"导入失败：无法读取文件（{exc}），导入已终止。")

        employees = self.parse_lines(lines)
        self._employees = employees
        return len(employees)

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts. Raises EmployeeImportError on errors."""
        employees = []
        seen_ids = set()
        first_row = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue

            fields = self._split_fields(line)

            if first_row:
                first_row = False
                if fields and fields[0].strip().lower() in HEADER_NAMES:
                    continue

            if len(fields) < 4:
                raise self._error(line_no, "字段缺失，每行必须包含姓名、员工ID、参与积分、工龄四个字段")
            if len(fields) > 4:
                raise self._error(line_no, "字段数量过多，每行必须且只能包含四个字段")

            name, employee_id, score_text, tenure_text = fields
            if not name or not employee_id or not score_text or not tenure_text:
                raise self._error(line_no, "存在缺失字段，每行必须包含姓名、员工ID、参与积分、工龄")

            if employee_id in seen_ids:
                raise self._error(line_no, f"员工ID重复：{employee_id}")

            score = self._parse_int(score_text)
            if score is None:
                raise self._error(line_no, f"参与积分必须为整数，当前值为：{score_text}")

            tenure = self._parse_int(tenure_text)
            if tenure is None or tenure < 0:
                raise self._error(line_no, f"工龄必须为非负整数（单位：月），当前值为：{tenure_text}")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            return [part.strip() for part in line.split(",")]
        if "\t" in line:
            return [part.strip() for part in line.split("\t")]
        parts = line.split()
        if len(parts) > 4:
            # Whitespace-separated: the name may contain spaces.
            return [" ".join(parts[:-3])] + parts[-3:]
        return parts

    @staticmethod
    def _parse_int(text):
        try:
            return int(text.strip())
        except (ValueError, AttributeError):
            return None

    @staticmethod
    def _error(line_no, reason):
        return EmployeeImportError(f"导入失败：第{line_no}行{reason}，导入已终止。")

    def show_statistics(self):
        """Print total headcount, department ratios and participation points distribution."""
        if not self._employees:
            print("No employee data loaded.")
            return

        total = len(self._employees)
        dept_counts = {}
        for emp in self._employees:
            dept = department_of(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        scores = [emp["score"] for emp in self._employees]

        print("==== Employee Statistics ====")
        print(f"Total employees: {total}")
        print("Department headcount ratios (by first 2 digits of employee ID):")
        for dept in sorted(dept_counts):
            count = dept_counts[dept]
            print(f"  Department {dept}: {count} ({count / total:.2%})")
        print("Participation points distribution:")
        print(f"  Maximum: {max(scores)}")
        print(f"  Minimum: {min(scores)}")
        print(f"  Average: {mean(scores):.2f}")

    def get_preview(self, descending=False, limit=10):
        """Return the top records sorted by length of employment."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:limit]]

    def show_preview(self, descending=False):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("No employee data loaded.")
            return
        order_text = "descending" if descending else "ascending"
        records = self.get_preview(descending=descending)
        print(f"==== Preview: top {len(records)} records by length of employment ({order_text}) ====")
        for index, emp in enumerate(records, start=1):
            print(
                f"{index:>3}. {emp['name']} | ID: {emp['employee_id']} | "
                f"Points: {emp['score']} | Tenure: {emp['tenure']} months"
            )

    def find_by_id(self, employee_id):
        """Return the employee record with the given ID, or None."""
        target = str(employee_id).strip()
        for emp in self._employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None

    def show_query(self, employee_id):
        """Print the employee record matching the given ID."""
        if not self._employees:
            print("No employee data loaded.")
            return
        emp = self.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID: {employee_id}")
            return
        print("==== Employee Record ====")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {department_of(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment: {emp['tenure']} months")
