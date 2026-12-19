"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeImportError(ValueError):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list: import, statistics, preview and query."""

    PREVIEW_LIMIT = 10
    REQUIRED_FIELDS = ("name", "employee ID", "participation points", "length of employment (months)")

    def __init__(self):
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def load_from_file(self, path):
        """Import an employee list from a CSV/text file.

        Each record must contain: name, employee ID, participation points (int),
        length of employment in months (int). Returns a list of employee dicts with
        keys: name, employee_id, score, tenure.
        """
        if not path or not self._file_utils.file_exists(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, UnicodeDecodeError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc

        employees = []
        first_content_line = True
        for line_no, raw_line in enumerate(lines, start=1):
            line = raw_line.strip()
            if not line:
                continue
            parts = self._split_fields(line)
            if first_content_line:
                first_content_line = False
                if len(parts) >= 4 and not self._is_int(parts[2]) and not self._is_int(parts[3]):
                    # Header line such as "name,employee_id,points,tenure"
                    continue
            employees.append(self._parse_record(parts, line_no))

        if not employees:
            raise EmployeeImportError("名单为空，没有可导入的员工记录。")
        return employees

    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _parse_record(self, parts, line_no):
        while len(parts) > 4 and parts[-1] == "":
            parts.pop()
        if len(parts) < 4:
            raise EmployeeImportError(
                f"第{line_no}行字段缺失：需要包含姓名、员工编号、参与积分、入职月数四个字段。"
            )
        if len(parts) > 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：字段数量超过四个（姓名、员工编号、参与积分、入职月数）。"
            )

        name, employee_id, points_text, tenure_text = parts
        if not name:
            raise EmployeeImportError(f"第{line_no}行字段缺失：姓名为空。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行字段缺失：员工编号为空。")
        if not points_text:
            raise EmployeeImportError(f"第{line_no}行字段缺失：参与积分为空。")
        if not tenure_text:
            raise EmployeeImportError(f"第{line_no}行字段缺失：入职月数为空。")
        if len(employee_id) < 2:
            raise EmployeeImportError(f"第{line_no}行格式错误：员工编号至少需要两位字符。")
        if not self._is_int(points_text):
            raise EmployeeImportError(f"第{line_no}行格式错误：参与积分必须为整数。")
        if not self._is_int(tenure_text):
            raise EmployeeImportError(f"第{line_no}行格式错误：入职月数必须为整数。")

        points = int(points_text)
        tenure = int(tenure_text)
        if points < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：参与积分不能为负数。")
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：入职月数不能为负数。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except (TypeError, ValueError):
            return False

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_code(employee_id):
        """Department code is parsed from the first 2 characters of the employee ID."""
        return employee_id[:2]

    def compute_statistics(self, employees):
        """Return summary statistics for the employee list."""
        total = len(employees)
        if total == 0:
            return {
                "total_count": 0,
                "departments": {},
                "max_points": 0,
                "min_points": 0,
                "average_points": 0.0,
            }
        counts = {}
        for employee in employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1
        departments = {
            code: {"headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        }
        scores = [employee["score"] for employee in employees]
        return {
            "total_count": total,
            "departments": departments,
            "max_points": max(scores),
            "min_points": min(scores),
            "average_points": sum(scores) / total,
        }

    def print_statistics(self, employees):
        """Print summary statistics of the employee list."""
        stats = self.compute_statistics(employees)
        print("==== Employee List Statistics ====")
        print(f"Total number of people: {stats['total_count']}")
        print("Department headcount ratios:")
        for code, info in stats["departments"].items():
            print(f"  Department {code}: {info['headcount']} people ({info['ratio'] * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['max_points']}")
        print(f"  Minimum: {stats['min_points']}")
        print(f"  Average: {stats['average_points']:.2f}")

    # ----------------------------------------------------------- preview/query
    def preview(self, employees, ascending=True):
        """Return up to 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[: self.PREVIEW_LIMIT]

    def find_by_id(self, employees, employee_id):
        """Return the employee with the exact given employee ID, or None."""
        target = (employee_id or "").strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return employee
        return None

    def print_records(self, records):
        """Print employee records in a table-like format."""
        if not records:
            print("No records to display.")
            return
        print(f"{'No.':<5}{'Name':<16}{'Employee ID':<14}{'Dept':<6}{'Points':<10}{'Tenure(months)':<15}")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:<5}{employee['name']:<16}{employee['employee_id']:<14}"
                f"{self.department_code(employee['employee_id']):<6}"
                f"{employee['score']:<10}{employee['tenure']:<15}"
            )
