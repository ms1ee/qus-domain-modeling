"""Employee list import, statistics, preview and query."""

import re
from collections import Counter

from utils.file_utils import FileUtils

HEADER_NAMES = {"name", "姓名", "员工姓名"}
FIELD_LABELS = ["姓名", "员工编号", "参与积分", "工龄（月）"]
INT_PATTERN = re.compile(r"^-?\d+$")
EMPLOYEE_ID_PATTERN = re.compile(r"^\d{2}[0-9A-Za-z]*$")
SPLIT_PATTERN = re.compile(r"[,\t;，；]")


def department_of(employee: dict) -> str:
    """Department code: the first 2 characters of the employee ID."""
    return str(employee["employee_id"])[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> bool:
        """Import a CSV/text employee file.

        Each record: name, employee ID, participation points, tenure (months).
        Returns True on success; on any format error prints a Chinese message
        and returns False (import terminated, existing data kept).
        """
        try:
            lines = self._file_utils.read_text_lines(path)
        except FileNotFoundError:
            print(f"错误：文件不存在：{path}")
            return False
        except (OSError, ValueError) as exc:
            print(f"错误：无法读取文件：{exc}")
            return False

        records = []
        seen_ids = set()
        first_content_line = True
        for lineno, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = [item.strip() for item in SPLIT_PATTERN.split(line)]
            if first_content_line:
                first_content_line = False
                if fields and fields[0].lower() in HEADER_NAMES:
                    continue
            try:
                record = self._parse_fields(fields, lineno)
            except ValueError as exc:
                print(f"导入失败：{exc}")
                return False
            if record["employee_id"] in seen_ids:
                print(f"导入失败：第{lineno}行员工编号「{record['employee_id']}」重复。")
                return False
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            print("导入失败：文件中没有有效的员工记录。")
            return False

        self.employees = records
        print(f"导入成功：共 {len(records)} 条员工记录。")
        return True

    def _parse_fields(self, fields: list, lineno: int) -> dict:
        """Validate one record and convert it to an employee dict."""
        if len(fields) < 4:
            missing = FIELD_LABELS[len(fields):]
            raise ValueError(
                f"第{lineno}行字段缺失：缺少 {'、'.join(missing)}。"
            )
        if len(fields) > 4:
            raise ValueError(
                f"第{lineno}行格式错误：应包含4个字段，实际为{len(fields)}个。"
            )
        name, employee_id, score_text, tenure_text = fields
        if not name:
            raise ValueError(f"第{lineno}行格式错误：姓名不能为空。")
        if not EMPLOYEE_ID_PATTERN.match(employee_id):
            raise ValueError(
                f"第{lineno}行格式错误：员工编号「{employee_id}」无效，需以两位数字开头。"
            )
        if not INT_PATTERN.match(score_text) or int(score_text) < 0:
            raise ValueError(
                f"第{lineno}行格式错误：参与积分必须为非负整数，实际为「{score_text}」。"
            )
        if not INT_PATTERN.match(tenure_text) or int(tenure_text) < 0:
            raise ValueError(
                f"第{lineno}行格式错误：工龄（月）必须为非负整数，实际为「{tenure_text}」。"
            )
        return {
            "name": name,
            "employee_id": employee_id,
            "score": int(score_text),
            "tenure": int(tenure_text),
        }

    # ----------------------------------------------------------------- summary
    def summary(self) -> dict:
        """Compute headcount, department ratios and points distribution."""
        total = len(self.employees)
        counts = Counter(department_of(e) for e in self.employees)
        department_counts = dict(sorted(counts.items()))
        department_ratios = {
            dept: (count / total if total else 0.0)
            for dept, count in department_counts.items()
        }
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": department_counts,
            "department_ratios": department_ratios,
            "score_max": max(scores) if scores else None,
            "score_min": min(scores) if scores else None,
            "score_avg": (sum(scores) / total) if scores else None,
        }

    def display_summary(self) -> None:
        """Print the summary statistics of the employee list."""
        if not self.employees:
            print("No employee data loaded.")
            return
        stats = self.summary()
        print("=== Employee List Summary ===")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of ID):")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept] * 100
            print(f"  Department {dept}: {count} ({ratio:.1f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------------- preview
    def preview(self, order: str = "desc", limit: int = 10) -> list:
        """Return and print the top records sorted by tenure.

        order: "asc" or "desc".
        """
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(
            self.employees,
            key=lambda e: e["tenure"],
            reverse=(order == "desc"),
        )[:limit]
        label = "ascending" if order == "asc" else "descending"
        print(f"=== Preview: top {limit} by tenure ({label}) ===")
        self._print_table(ordered)
        return ordered

    def query_by_id(self, employee_id: str):
        """Return the employee with the given ID, or None if not found."""
        target = str(employee_id).strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None

    # ------------------------------------------------------------------ helper
    def _print_table(self, rows: list) -> None:
        if not rows:
            print("No records to display.")
            return
        header = f"{'No.':<5}{'Name':<12}{'Employee ID':<14}{'Dept':<6}{'Points':<8}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for index, emp in enumerate(rows, 1):
            print(
                f"{index:<5}{emp['name']:<12}{emp['employee_id']:<14}"
                f"{department_of(emp):<6}{emp['score']:<8}{emp['tenure']:<10}"
            )
