"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files.

    Each employee is a dict with keys:
        "name", "employee_id", "score" (participation points, int),
        "tenure" (length of employment in months, int).
    """

    HEADER_KEYWORDS = {"name", "姓名"}
    SEPARATORS = ("\t", ",", "，", ";", "；")

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee list. Returns the list of employees.

        Expected fields per line: name, employee ID, participation points,
        length of employment (months). Lines starting with '#' and empty lines
        are ignored. An optional header line (name/姓名 in first column) is skipped.
        Raises EmployeeImportError (with a Chinese message) on any problem.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        employees = []
        seen_ids = set()
        first_data_line = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in self.HEADER_KEYWORDS:
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：字段缺失，应包含 姓名、工号、参与积分、在职月数 四个字段。"
                )

            name, emp_id, points_text, tenure_text = fields[0], fields[1], fields[2], fields[3]

            if not name or not emp_id or not points_text or not tenure_text:
                raise EmployeeImportError(f"第{lineno}行格式错误：存在空字段。")

            if not (emp_id.isdigit() and len(emp_id) >= 2):
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：工号必须为至少两位的数字（前两位为部门代码）。"
                )

            try:
                score = int(points_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行格式错误：参与积分必须为整数。")

            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行格式错误：在职月数必须为整数。")

            if score < 0:
                raise EmployeeImportError(f"第{lineno}行格式错误：参与积分不能为负数。")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行格式错误：在职月数不能为负数。")

            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行错误：工号 {emp_id} 重复。")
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
            raise EmployeeImportError("文件中没有有效的员工记录。")

        self.employees = employees
        return employees

    def _split_fields(self, line):
        for sep in self.SEPARATORS:
            if sep in line:
                return [field.strip() for field in line.split(sep)]
        return line.split()

    # ------------------------------------------------------------------
    # State helpers
    # ------------------------------------------------------------------
    def has_data(self):
        return bool(self.employees)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def get_statistics(self):
        """Return summary statistics as a dict."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }
        dept_counts = Counter(emp["employee_id"][:2] for emp in self.employees)
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(dept_counts.items())
        }
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_statistics(self):
        stats = self.get_statistics()
        if stats["total"] == 0:
            return "No employee data loaded."
        lines = [
            "---- Employee Statistics ----",
            f"Total number of people: {stats['total']}",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for dept, info in stats["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['score_max']}")
        lines.append(f"  Minimum: {stats['score_min']}")
        lines.append(f"  Average: {stats['score_avg']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="desc", limit=10):
        """Return up to `limit` records sorted by length of employment.

        order: "asc" for ascending, "desc" for descending.
        """
        reverse = order != "asc"
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=reverse)
        return ordered[:limit]

    def find_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def format_table(self, records):
        header = f"{'#':>3}  {'Name':<16} {'Employee ID':<12} {'Dept':<5} {'Points':>8} {'Tenure(m)':>10}"
        lines = [header, "-" * len(header)]
        for idx, emp in enumerate(records, start=1):
            lines.append(
                f"{idx:>3}  {emp['name']:<16} {emp['employee_id']:<12} "
                f"{emp['employee_id'][:2]:<5} {emp['score']:>8} {emp['tenure']:>10}"
            )
        if not records:
            lines.append("(no records)")
        return "\n".join(lines)
