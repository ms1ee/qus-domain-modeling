"""Employee list import, statistics, preview and query."""

import csv
from statistics import fmean

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee file is missing or malformed. Message is in Chinese."""


def get_department(employee_id: str) -> str:
    """Department is parsed from the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    HEADER_TOKENS = ("姓名", "name", "Name")

    def __init__(self):
        self.employees: list[dict] = []

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def import_file(self, path: str, file_utils: FileUtils | None = None) -> int:
        """Import employees from a CSV/text file. Returns the number imported."""
        fu = file_utils or FileUtils()
        try:
            lines = fu.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except ValueError as exc:
            raise EmployeeImportError(str(exc))
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")
        self.employees = self.parse_lines(lines)
        return len(self.employees)

    def parse_lines(self, lines: list[str]) -> list[dict]:
        employees: list[dict] = []
        seen_ids: set[str] = set()
        first_data_line = True

        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_fields(line)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].strip() in self.HEADER_TOKENS:
                    continue  # optional header row

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：需要包含姓名、工号、参与积分、在职月数四个字段，"
                    f"实际只有{len(fields)}个字段。"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：应只包含四个字段（姓名、工号、参与积分、在职月数），"
                    f"实际有{len(fields)}个字段。"
                )

            name, emp_id, score_text, tenure_text = (f.strip() for f in fields)
            if not name:
                raise EmployeeImportError(f"第{lineno}行字段缺失：姓名为空。")
            if not emp_id:
                raise EmployeeImportError(f"第{lineno}行字段缺失：工号为空。")
            if len(emp_id) < 2:
                raise EmployeeImportError(f"第{lineno}行格式错误：工号长度不足2位，无法解析部门。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行格式错误：工号重复（{emp_id}）。")
            if not score_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：参与积分为空。")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行字段缺失：在职月数为空。")

            score = self._parse_non_negative_int(score_text, lineno, "参与积分")
            tenure = self._parse_non_negative_int(tenure_text, lineno, "在职月数")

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
        return employees

    @staticmethod
    def _split_fields(line: str) -> list[str]:
        line = line.replace("，", ",")
        if "," in line:
            return next(csv.reader([line]))
        if "\t" in line:
            return line.split("\t")
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text: str, lineno: int, label: str) -> int:
        try:
            value = int(text)
        except ValueError:
            raise EmployeeImportError(f"第{lineno}行格式错误：{label}必须为整数，实际为“{text}”。")
        if value < 0:
            raise EmployeeImportError(f"第{lineno}行格式错误：{label}不能为负数。")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def get_statistics(self) -> dict:
        total = len(self.employees)
        dept_counts: dict[str, int] = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        dept_ratios = {
            dept: (count / total if total else 0.0)
            for dept, count in sorted(dept_counts.items())
        }
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": fmean(scores) if scores else 0.0,
        }

    def print_statistics(self) -> None:
        stats = self.get_statistics()
        print("\n--- Employee statistics ---")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios:")
        for dept, ratio in stats["department_ratios"].items():
            count = stats["department_counts"][dept]
            print(f"  Department {dept}: {count} ({ratio * 100:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, order: str = "desc", limit: int = 10) -> list[dict]:
        reverse = order != "asc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return [dict(e) for e in ordered[:limit]]

    def print_preview(self, order: str = "desc", limit: int = 10) -> None:
        rows = self.preview(order=order, limit=limit)
        label = "ascending" if order == "asc" else "descending"
        print(f"\n--- Preview: top {limit} by tenure ({label}) ---")
        print(f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Points':<9}{'Tenure(m)':<10}")
        for i, e in enumerate(rows, start=1):
            print(f"{i:<5}{e['name']:<14}{e['employee_id']:<14}{e['score']:<9}{e['tenure']:<10}")

    def query_by_id(self, employee_id: str) -> dict | None:
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return dict(emp)
        return None
