"""Employee list import, statistics, preview and query."""

import csv
import os
from collections import Counter
from typing import Dict, List

HEADER_NAME_TOKENS = {"name", "姓名"}
HEADER_POINTS_TOKENS = {"points", "score", "积分", "participation points", "participation_points"}


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported."""


class EmployeeManager:
    """Manages the employee list: import, summary statistics, preview and query."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self.employees: List[Dict] = []

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> List[Dict]:
        """Import employees from a CSV/text file. Raises EmployeeImportError on failure."""
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                text = handle.read()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码错误，请使用UTF-8编码，导入已终止。")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}，导入已终止。")
        self.employees = self.parse_text(text)
        return self.employees

    def parse_text(self, text: str) -> List[Dict]:
        """Parse employee records from text. Fields: name, employee ID, points, tenure (months)."""
        records: List[Dict] = []
        first_line = True
        for lineno, raw in enumerate(text.splitlines(), start=1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split_line(line)
            if first_line:
                first_line = False
                if len(fields) >= 3 and (
                    fields[0].lower() in HEADER_NAME_TOKENS
                    or fields[2].lower() in HEADER_POINTS_TOKENS
                ):
                    continue  # optional header line
            records.append(self._parse_record(fields, lineno))
        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split_line(line: str) -> List[str]:
        if "," in line:
            fields = next(csv.reader([line]))
        elif "\t" in line:
            fields = line.split("\t")
        else:
            fields = line.split()
        return [field.strip() for field in fields]

    def _parse_record(self, fields: List[str], lineno: int) -> Dict:
        if len(fields) < 4:
            raise EmployeeImportError(
                f"第{lineno}行格式错误：字段缺失（需要包含姓名、工号、参与积分、工龄4个字段），导入已终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{lineno}行格式错误：字段数量过多（应为4个字段），导入已终止。"
            )
        name, employee_id, points_text, tenure_text = fields
        labels = ("姓名", "工号", "参与积分", "工龄")
        for label, value in zip(labels, fields):
            if not value:
                raise EmployeeImportError(f"第{lineno}行字段缺失：{label}，导入已终止。")
        if len(employee_id) < 2 or not (employee_id[0].isdigit() and employee_id[1].isdigit()):
            raise EmployeeImportError(
                f"第{lineno}行工号格式错误：工号前两位必须为数字，导入已终止。"
            )
        points = self._parse_non_negative_int(points_text, lineno, "参与积分")
        tenure = self._parse_non_negative_int(tenure_text, lineno, "工龄")
        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    @staticmethod
    def _parse_non_negative_int(value: str, lineno: int, label: str) -> int:
        try:
            number = int(value)
        except ValueError:
            raise EmployeeImportError(f"第{lineno}行格式错误：{label}必须为整数，导入已终止。")
        if number < 0:
            raise EmployeeImportError(f"第{lineno}行格式错误：{label}不能为负数，导入已终止。")
        return number

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department code is the first 2 digits of the employee ID."""
        return employee_id[:2]

    def summary(self) -> Dict:
        """Compute summary statistics for the loaded employees."""
        total = len(self.employees)
        if total == 0:
            return {
                "total": 0,
                "department_counts": {},
                "department_ratios": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(counts.items())),
            "department_ratios": {d: c / total for d, c in sorted(counts.items())},
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self) -> None:
        """Print summary statistics to the terminal."""
        stats = self.summary()
        print("\n=== Employee List Summary ===")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (by first 2 digits of employee ID):")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept] * 100
            print(f"  Dept {dept}: {count} ({ratio:.2f}%)")
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------------- preview/query
    def preview(self, descending: bool = True) -> List[Dict]:
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_LIMIT]

    def print_preview(self, descending: bool = True) -> None:
        """Print the top 10 records sorted by tenure."""
        if not self.employees:
            print("No employee data loaded.")
            return
        order = "descending" if descending else "ascending"
        print(f"\n=== Preview: top {self.PREVIEW_LIMIT} by tenure ({order}) ===")
        for idx, e in enumerate(self.preview(descending), start=1):
            print(
                f"{idx:>3}. {e['name']} | ID: {e['employee_id']} | "
                f"Points: {e['score']} | Tenure: {e['tenure']} months"
            )

    def query_by_id(self, employee_id: str) -> List[Dict]:
        """Return all employees whose ID exactly matches employee_id."""
        target = employee_id.strip()
        return [e for e in self.employees if e["employee_id"] == target]

    def print_query(self, employee_id: str) -> None:
        """Print the result of an employee ID query."""
        matches = self.query_by_id(employee_id)
        if not matches:
            print(f"No employee found with ID {employee_id}.")
            return
        for e in matches:
            print(
                f"Name: {e['name']} | ID: {e['employee_id']} | Dept: {self.department_of(e['employee_id'])} | "
                f"Points: {e['score']} | Tenure: {e['tenure']} months"
            )
