"""Employee list import, statistics, preview and query."""

import os
from datetime import datetime


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported (message is in Chinese)."""


HEADER_KEYWORDS = {"name", "姓名", "employee_id", "employeeid", "工号", "id"}


def _is_non_negative_int(text):
    return text.isdigit()


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is a dict with keys: "name", "employee_id", "score", "tenure".
    """

    def __init__(self):
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------ import
    def _split_fields(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def import_file(self, path):
        """Import an employee list from a CSV/text file.

        Expected fields per record: name, employee ID, participation points
        (integer), length of employment in months (integer). An optional
        header line is skipped automatically.

        Raises EmployeeImportError with a Chinese message on any failure.
        """
        path = str(path).strip().strip('"').strip("'")
        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise EmployeeImportError("文件编码无法识别，请使用 UTF-8 编码保存文件")
        except OSError as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        records = []
        seen_ids = set()
        first_record = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if len(fields) == 4 and fields[0].lower() in HEADER_KEYWORDS:
                    continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行缺少字段：需要姓名、工号、参与积分、工龄（月）四项，"
                    f"当前仅有{len(fields)}项，导入已终止"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段数量错误：应为4项，当前为{len(fields)}项，导入已终止"
                )

            name, employee_id, points_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{lineno}行缺少姓名，导入已终止")
            if not employee_id:
                raise EmployeeImportError(f"第{lineno}行缺少工号，导入已终止")
            if not points_text:
                raise EmployeeImportError(f"第{lineno}行缺少参与积分，导入已终止")
            if not tenure_text:
                raise EmployeeImportError(f"第{lineno}行缺少工龄（月），导入已终止")
            if len(employee_id) < 2:
                raise EmployeeImportError(f"第{lineno}行工号格式错误：工号至少需要2位，导入已终止")
            if not _is_non_negative_int(points_text):
                raise EmployeeImportError(
                    f"第{lineno}行参与积分格式错误：必须为整数，导入已终止"
                )
            if not _is_non_negative_int(tenure_text):
                raise EmployeeImportError(
                    f"第{lineno}行工龄（月）格式错误：必须为整数，导入已终止"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{employee_id}，导入已终止")
            seen_ids.add(employee_id)

            records.append({
                "name": name,
                "employee_id": employee_id,
                "score": int(points_text),
                "tenure": int(tenure_text),
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止")

        self.employees = records
        self.source_file = os.path.abspath(path)
        self.imported_at = datetime.now()
        return list(self.employees)

    # -------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee):
        """Department code is the first 2 digits (characters) of the employee ID."""
        return str(employee["employee_id"])[:2]

    def get_statistics(self):
        """Return summary statistics for the loaded list."""
        total = len(self.employees)
        counts = {}
        for emp in self.employees:
            dept = self.department_of(emp)
            counts[dept] = counts.get(dept, 0) + 1
        departments = []
        for dept in sorted(counts):
            departments.append({
                "code": dept,
                "headcount": counts[dept],
                "ratio": counts[dept] / total if total else 0.0,
            })
        points = [emp["score"] for emp in self.employees]
        stats = {
            "total": total,
            "departments": departments,
            "points_max": max(points) if points else None,
            "points_min": min(points) if points else None,
            "points_avg": (sum(points) / total) if total else None,
        }
        return stats

    def format_summary(self):
        """Return the summary statistics as printable text."""
        if not self.employees:
            return "No employee list loaded."
        stats = self.get_statistics()
        lines = [
            "=== Employee List Summary ===",
            f"Source file : {self.source_file}",
            f"Imported at : {self.imported_at:%Y-%m-%d %H:%M:%S}",
            f"Total people: {stats['total']}",
            "Department headcount ratios (by first 2 digits of employee ID):",
        ]
        for dept in stats["departments"]:
            lines.append(
                f"  Dept {dept['code']}: {dept['headcount']} people ({dept['ratio'] * 100:.2f}%)"
            )
        lines.append("Participation points distribution:")
        lines.append(f"  Maximum: {stats['points_max']}")
        lines.append(f"  Minimum: {stats['points_min']}")
        lines.append(f"  Average: {stats['points_avg']:.2f}")
        return "\n".join(lines)

    # ----------------------------------------------------------- preview/query
    def preview(self, order="asc", limit=10):
        """Top `limit` records sorted by length of employment."""
        reverse = str(order).lower() == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:limit]

    def format_preview(self, order="asc", limit=10):
        rows = self.preview(order, limit)
        if not rows:
            return "No employee records to preview."
        direction = "descending" if str(order).lower() == "desc" else "ascending"
        lines = [f"=== Top {limit} by length of employment ({direction}) ==="]
        for idx, emp in enumerate(rows, start=1):
            lines.append(self.format_employee_line(idx, emp))
        return "\n".join(lines)

    def find_by_id(self, employee_id):
        """Exact match on employee ID. Returns the employee dict or None."""
        key = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == key:
                return emp
        return None

    def format_employee_line(self, index, emp):
        dept = self.department_of(emp)
        return (
            f"{index:>3}. {emp['name']:<12} ID: {emp['employee_id']:<10} "
            f"Dept: {dept:<3} Points: {emp['score']:>6} Tenure: {emp['tenure']:>4} months"
        )
