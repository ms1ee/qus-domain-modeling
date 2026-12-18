"""Employee list management: import, summary statistics, preview and query."""
from __future__ import annotations

import os
from typing import Optional

DEPARTMENT_PREFIX_LENGTH = 2
PREVIEW_LIMIT = 10
DELIMITERS = (",", "\t", ";", "\uff0c")
HEADER_KEYWORDS = (
    "name", "id", "score", "tenure", "points", "month",
    "\u59d3\u540d", "\u7f16\u53f7", "\u5de5\u53f7", "\u79ef\u5206", "\u5de5\u9f84", "\u5de5\u4f5c\u5e74\u9650",
)
FIELD_MISSING_MESSAGE = (
    "\u5b57\u6bb5\u7f3a\u5931\u6216\u683c\u5f0f\u4e0d\u6b63\u786e"
    "\uff08\u5e94\u5305\u542b\uff1a\u59d3\u540d\u3001\u5458\u5de5\u7f16\u53f7\u3001\u53c2\u4e0e\u79ef\u5206\u3001\u5de5\u4f5c\u5e74\u9650\uff09"
)


class EmployeeImportError(Exception):
    """Raised when the employee file cannot be imported. Message is in Chinese."""


def get_department(employee_id: str) -> str:
    """Department code = first two digits of the employee ID."""
    return str(employee_id)[:DEPARTMENT_PREFIX_LENGTH]


class EmployeeManager:
    """Holds the imported employee list and offers summary, preview and query."""

    def __init__(self) -> None:
        self.employees: list[dict] = []
        self.source_path: Optional[str] = None

    # ------------------------------------------------------------------ import
    def import_file(self, path: str) -> int:
        """Import a CSV/text employee file. Returns the number of imported records.

        Raises EmployeeImportError (Chinese message) on any format problem.
        """
        if not path or not os.path.isfile(path):
            raise EmployeeImportError(f"\u6587\u4ef6\u4e0d\u5b58\u5728: {path}")
        lines = self._read_lines(path)

        records: list[dict] = []
        seen_ids: set[str] = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff")
            if not line or line.startswith("#"):
                continue
            fields, delimited = self._split(line)
            try:
                record = self._parse_record(fields, line_no, delimited)
            except EmployeeImportError:
                if first_row and self._is_header(fields):
                    first_row = False
                    continue
                raise
            first_row = False
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"\u7b2c{line_no}\u884c: \u5458\u5de5\u7f16\u53f7\u91cd\u590d: {record['employee_id']}"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("\u6587\u4ef6\u4e2d\u6ca1\u6709\u6709\u6548\u7684\u5458\u5de5\u6570\u636e")

        self.employees = records
        self.source_path = os.path.abspath(path)
        return len(records)

    def _read_lines(self, path: str) -> list[str]:
        for encoding in ("utf-8-sig", "gbk"):
            try:
                with open(path, "r", encoding=encoding) as handle:
                    return handle.readlines()
            except UnicodeDecodeError:
                continue
            except OSError as exc:
                raise EmployeeImportError(f"\u65e0\u6cd5\u8bfb\u53d6\u6587\u4ef6: {exc}") from exc
        raise EmployeeImportError("\u6587\u4ef6\u7f16\u7801\u65e0\u6cd5\u8bc6\u522b\uff08\u8bf7\u4f7f\u7528 UTF-8 \u6216 GBK\uff09")

    def _split(self, line: str) -> tuple[list[str], bool]:
        for delim in DELIMITERS:
            if delim in line:
                return [part.strip() for part in line.split(delim)], True
        return line.split(), False

    def _is_header(self, fields: list[str]) -> bool:
        text = " ".join(fields).lower()
        return any(keyword in text for keyword in HEADER_KEYWORDS)

    def _parse_record(self, fields: list[str], line_no: int, delimited: bool) -> dict:
        if delimited:
            if len(fields) != 4 or any(not f for f in fields):
                raise EmployeeImportError(f"\u7b2c{line_no}\u884c: {FIELD_MISSING_MESSAGE}")
            name, emp_id, score_text, tenure_text = fields
        else:
            if len(fields) < 4:
                raise EmployeeImportError(f"\u7b2c{line_no}\u884c: {FIELD_MISSING_MESSAGE}")
            name = " ".join(fields[:-3])
            emp_id, score_text, tenure_text = fields[-3:]

        if not name:
            raise EmployeeImportError(f"\u7b2c{line_no}\u884c: \u59d3\u540d\u4e0d\u80fd\u4e3a\u7a7a")
        if len(emp_id) < DEPARTMENT_PREFIX_LENGTH or not emp_id[:DEPARTMENT_PREFIX_LENGTH].isdigit():
            raise EmployeeImportError(
                f"\u7b2c{line_no}\u884c: \u5458\u5de5\u7f16\u53f7\u683c\u5f0f\u4e0d\u6b63\u786e"
                "\uff08\u9700\u4ee5\u4e24\u4f4d\u6570\u5b57\u5f00\u5934\uff09"
            )
        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(f"\u7b2c{line_no}\u884c: \u53c2\u4e0e\u79ef\u5206\u5fc5\u987b\u4e3a\u6574\u6570") from None
        if score < 0:
            raise EmployeeImportError(f"\u7b2c{line_no}\u884c: \u53c2\u4e0e\u79ef\u5206\u4e0d\u80fd\u4e3a\u8d1f\u6570")
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(
                f"\u7b2c{line_no}\u884c: \u5de5\u4f5c\u5e74\u9650\u5fc5\u987b\u4e3a\u975e\u8d1f\u6574\u6570\uff08\u6708\uff09"
            ) from None
        if tenure < 0:
            raise EmployeeImportError(
                f"\u7b2c{line_no}\u884c: \u5de5\u4f5c\u5e74\u9650\u4e0d\u80fd\u4e3a\u8d1f\u6570"
            )
        return {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}

    # ----------------------------------------------------------------- summary
    def get_summary(self) -> dict:
        """Return total count, department ratios and points statistics."""
        total = len(self.employees)
        counts: dict[str, int] = {}
        for emp in self.employees:
            dept = get_department(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": count / total}
            for dept, count in sorted(counts.items())
        }
        if total:
            scores = [emp["score"] for emp in self.employees]
            score_stats = {"max": max(scores), "min": min(scores), "avg": sum(scores) / total}
        else:
            score_stats = None
        return {"total": total, "departments": departments, "score": score_stats}

    def summary_lines(self) -> list[str]:
        """Human-readable summary statistics."""
        summary = self.get_summary()
        lines = [
            "=== Employee Summary ===",
            f"Total employees: {summary['total']}",
            "Department headcount ratio (first 2 digits of employee ID):",
        ]
        for dept, info in summary["departments"].items():
            lines.append(f"  Dept {dept}: {info['count']} ({info['ratio'] * 100:.2f}%)")
        stats = summary["score"]
        if stats:
            lines.append("Participation points distribution:")
            lines.append(f"  Maximum: {stats['max']}")
            lines.append(f"  Minimum: {stats['min']}")
            lines.append(f"  Average: {stats['avg']:.2f}")
        return lines

    # ----------------------------------------------------------------- preview
    def preview(self, descending: bool = False) -> list[dict]:
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[:PREVIEW_LIMIT]

    def preview_lines(self, descending: bool = False) -> list[str]:
        order = "descending" if descending else "ascending"
        lines = [f"=== Preview: top {PREVIEW_LIMIT} by tenure ({order}) ==="]
        lines.append(f"  {'No.':<5}{'Name':<14}{'Employee ID':<14}{'Points':<8}{'Tenure(m)':<10}")
        for index, emp in enumerate(self.preview(descending), start=1):
            lines.append(
                f"  {index:<5}{emp['name']:<14}{emp['employee_id']:<14}"
                f"{emp['score']:<8}{emp['tenure']:<10}"
            )
        return lines

    # ------------------------------------------------------------------- query
    def query(self, employee_id: str) -> Optional[dict]:
        """Exact lookup by employee ID. Returns the record or None."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
