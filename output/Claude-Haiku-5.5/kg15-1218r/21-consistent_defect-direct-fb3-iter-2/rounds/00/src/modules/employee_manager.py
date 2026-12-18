"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing fields or is malformed.

    The message is in Chinese and is shown directly to the user.
    """


SPLIT_PATTERN = re.compile(r"[,\t;，；]")
HEADER_KEYWORDS = (
    "name", "employee_id", "employee id", "id", "score", "points", "tenure",
    "姓名", "工号", "积分", "参与积分", "入职", "工龄",
)


def department_of(employee_id):
    """Return the department code: the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


def _is_int(text):
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


def format_employee_table(records, start_index=1):
    """Format employee records as a fixed-width text table."""
    header = (
        f"{'No.':<6}{'Name':<12}{'Employee ID':<14}{'Dept':<6}"
        f"{'Points':>8}{'Tenure(mo)':>12}"
    )
    lines = [header, "-" * len(header)]
    for idx, emp in enumerate(records, start=start_index):
        lines.append(
            f"{idx:<6}{emp['name']:<12}{emp['employee_id']:<14}"
            f"{department_of(emp['employee_id']):<6}"
            f"{emp['score']:>8}{emp['tenure']:>12}"
        )
    return lines


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    def import_file(self, path):
        """Import employees from a CSV/text file.

        On failure an EmployeeImportError is raised and the existing list is kept.
        """
        lines = self.file_utils.read_text_lines(path)
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts; raises EmployeeImportError on problems."""
        records = []
        seen_ids = set()
        first_data_line = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = [part.strip() for part in SPLIT_PATTERN.split(line)]

            if first_data_line:
                first_data_line = False
                lowered = line.lower()
                looks_like_header = any(key in lowered for key in HEADER_KEYWORDS)
                if looks_like_header and not (len(fields) == 4 and _is_int(fields[2]) and _is_int(fields[3])):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：每行必须包含姓名、工号、参与积分、入职月数共4个字段"
                    f"（当前为{len(fields)}个字段）。导入已终止。"
                )
            name, employee_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{lineno}行缺少姓名字段。导入已终止。")
            if not employee_id:
                raise EmployeeImportError(f"第{lineno}行缺少工号字段。导入已终止。")
            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第{lineno}行工号格式错误：工号至少需要2位字符以解析部门。导入已终止。"
                )
            if not _is_int(score_text):
                raise EmployeeImportError(f"第{lineno}行参与积分格式错误：必须为整数。导入已终止。")
            if not _is_int(tenure_text) or int(tenure_text) < 0:
                raise EmployeeImportError(
                    f"第{lineno}行入职月数格式错误：必须为非负整数。导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{employee_id}。导入已终止。")
            seen_ids.add(employee_id)
            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。导入已终止。")
        return records

    def summary_lines(self):
        """Return summary statistics as lines of text."""
        emps = self.employees
        if not emps:
            return ["No employee data loaded."]
        total = len(emps)
        counts = Counter(department_of(e["employee_id"]) for e in emps)
        scores = [e["score"] for e in emps]
        lines = [
            "=== Employee Summary ===",
            f"Total employees: {total}",
            "Department headcount ratios:",
        ]
        for dept in sorted(counts):
            lines.append(f"  Dept {dept}: {counts[dept]} ({counts[dept] / total * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {max(scores)}, min: {min(scores)}, "
            f"average: {sum(scores) / total:.2f}"
        )
        return lines

    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ranked[:10]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
