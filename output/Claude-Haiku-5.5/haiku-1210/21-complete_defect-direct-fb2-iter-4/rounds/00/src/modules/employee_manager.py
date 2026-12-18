"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


HEADER_NAME_KEYWORDS = {"name", "姓名"}


def department_of(employee_id):
    """Department is parsed from the first 2 digits of the employee ID."""
    return employee_id[:2]


def _split_fields(line):
    """Split a record line by comma, tab, semicolon, or whitespace."""
    line = line.replace("，", ",")
    for separator in (",", "\t", ";"):
        if separator in line:
            return [part.strip() for part in line.split(separator)]
    return line.split()


def _parse_non_negative_int(text, line_no, label):
    value = text.strip()
    if not value:
        raise EmployeeImportError(f"第{line_no}行：{label}为空，导入已终止。")
    try:
        number = int(value)
    except ValueError:
        raise EmployeeImportError(
            f"第{line_no}行：{label}“{value}”不是有效的整数，导入已终止。"
        ) from None
    if number < 0:
        raise EmployeeImportError(f"第{line_no}行：{label}不能为负数，导入已终止。")
    return number


def parse_employee_lines(lines):
    """Parse raw text lines into a list of employee dicts.

    Each record must contain: name, employee ID, participation points (integer),
    and length of employment in months (integer). An optional header row is skipped.
    """
    employees = []
    seen_ids = set()
    first_record = True

    for line_no, raw in enumerate(lines, start=1):
        line = raw.strip().lstrip("\ufeff").strip()
        if not line or line.startswith("#"):
            continue

        fields = _split_fields(line)
        if first_record:
            first_record = False
            if fields and fields[0].lower() in HEADER_NAME_KEYWORDS:
                continue

        if len(fields) != 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：每行需包含姓名、工号、参与积分、工龄（月）4个字段，"
                f"当前为{len(fields)}个字段，导入已终止。"
            )

        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"第{line_no}行：姓名为空，导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"第{line_no}行：工号为空，导入已终止。")
        if len(employee_id) < 2 or not employee_id.isdigit():
            raise EmployeeImportError(
                f"第{line_no}行：工号“{employee_id}”格式错误，工号必须为至少2位的数字，导入已终止。"
            )
        if employee_id in seen_ids:
            raise EmployeeImportError(f"第{line_no}行：工号“{employee_id}”重复，导入已终止。")

        score = _parse_non_negative_int(score_text, line_no, "参与积分")
        tenure = _parse_non_negative_int(tenure_text, line_no, "工龄（月）")

        seen_ids.add(employee_id)
        employees.append(
            {
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            }
        )

    return employees


def format_record_table(records):
    """Format employee records as a text table."""
    if not records:
        return "No records to display."
    header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<9}{'Tenure(m)':<10}"
    lines = [header, "-" * len(header)]
    for index, employee in enumerate(records, start=1):
        lines.append(
            f"{index:<5}{employee['name']:<12}{employee['employee_id']:<14}"
            f"{department_of(employee['employee_id']):<6}{employee['score']:<9}"
            f"{employee['tenure']:<10}"
        )
    return "\n".join(lines)


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    def has_employees(self):
        return bool(self._employees)

    def import_file(self, path):
        """Import an employee list file. Returns the number of imported employees.

        Raises EmployeeImportError with a Chinese message on any failure; the
        previously loaded list is kept unchanged in that case.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。") from None
        except ValueError:
            raise EmployeeImportError("文件编码无法识别（请使用UTF-8或GBK编码），导入已终止。") from None

        employees = parse_employee_lines(lines)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")

        self._employees = employees
        return len(employees)

    def get_summary(self):
        """Return summary statistics as a dict."""
        total = len(self._employees)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": None,
                "score_min": None,
                "score_avg": None,
            }

        counts = {}
        for employee in self._employees:
            dept = department_of(employee["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1

        departments = {
            dept: {"count": count, "ratio": count / total * 100.0}
            for dept, count in sorted(counts.items())
        }

        scores = [employee["score"] for employee in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def format_summary(self):
        """Return a human-readable summary text."""
        summary = self.get_summary()
        if summary["total"] == 0:
            return "No employee list has been imported."

        lines = [
            "=== Employee Summary ===",
            f"Total employees: {summary['total']}",
            "",
            "Department headcount ratios (department = first 2 digits of employee ID):",
        ]
        for dept, info in summary["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio']:.2f}%)")
        lines.extend(
            [
                "",
                "Participation points distribution:",
                f"  Maximum: {summary['score_max']}",
                f"  Minimum: {summary['score_min']}",
                f"  Average: {summary['score_avg']:.2f}",
            ]
        )
        return "\n".join(lines)

    def preview(self, descending=False):
        """Return top 10 records sorted by length of employment."""
        ordered = sorted(
            self._employees,
            key=lambda employee: employee["tenure"],
            reverse=descending,
        )
        return ordered[: self.PREVIEW_LIMIT]

    def query_by_id(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
