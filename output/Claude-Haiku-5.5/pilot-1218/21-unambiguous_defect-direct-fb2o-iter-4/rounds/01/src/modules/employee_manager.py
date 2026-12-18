"""Employee list import, statistics, preview and query."""

import collections

from utils.file_utils import FileUtils


class EmployeeFormatError(ValueError):
    """Raised when the employee file is missing fields or has an incorrect format."""


class EmployeeManager:
    """Manages the employee list used for the lottery."""

    PREVIEW_LIMIT = 10
    HEADER_KEYWORDS = ("name", "姓名", "employee_id", "员工编号", "工号")

    def __init__(self):
        self._employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    @property
    def employees(self):
        """Return a copy of the loaded employee list."""
        return [dict(e) for e in self._employees]

    def load_from_file(self, path):
        """Load employees from a CSV/text file. Returns the number of records loaded.

        Expected fields per line: name, employee_id, score(points), tenure(months).
        Any format error raises EmployeeFormatError and leaves the current list unchanged.
        """
        lines = self._file_utils.read_lines(path)
        parsed = []
        seen_ids = set()
        first_content_line = True

        for line_no, raw in enumerate(lines, 1):
            line = raw.strip()
            if not line:
                continue
            fields = self._split(line)
            if first_content_line:
                first_content_line = False
                if self._is_header(fields):
                    continue
            emp = self._parse_fields(fields, line_no)
            if emp["employee_id"] in seen_ids:
                raise EmployeeFormatError(
                    f"第{line_no}行错误：员工编号 {emp['employee_id']} 重复")
            seen_ids.add(emp["employee_id"])
            parsed.append(emp)

        if not parsed:
            raise EmployeeFormatError("文件中没有有效的员工记录")

        self._employees = parsed
        return len(parsed)

    def _split(self, line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    def _is_header(self, fields):
        joined = " ".join(fields).lower()
        return any(keyword.lower() in joined for keyword in self.HEADER_KEYWORDS)

    def _parse_fields(self, fields, line_no):
        if len(fields) < 4:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：缺少字段（需要姓名、员工编号、参与积分、工龄月数，共4个字段）")
        if len(fields) > 4:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：字段数量过多（应为4个字段）")
        name, emp_id, score_s, tenure_s = fields
        if not all([name, emp_id, score_s, tenure_s]):
            raise EmployeeFormatError(f"第{line_no}行格式错误：存在空字段")
        if not emp_id.isdigit() or len(emp_id) < 2:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：员工编号必须为至少2位的数字")
        score = self._parse_non_negative_int(score_s, "参与积分", line_no)
        tenure = self._parse_non_negative_int(tenure_s, "工龄（月）", line_no)
        return {"name": name, "employee_id": emp_id, "score": score, "tenure": tenure}

    def _parse_non_negative_int(self, text, label, line_no):
        try:
            value = int(text)
        except ValueError:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：{label} 必须为整数，当前值为 '{text}'") from None
        if value < 0:
            raise EmployeeFormatError(f"第{line_no}行格式错误：{label} 不能为负数")
        return value

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    def statistics(self):
        """Compute summary statistics as a dictionary."""
        total = len(self._employees)
        counter = collections.Counter(e["employee_id"][:2] for e in self._employees)
        departments = {
            dept: {"count": cnt, "ratio": cnt * 100.0 / total}
            for dept, cnt in counter.items()
        }
        scores = [e["score"] for e in self._employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": sum(scores) / total if total else 0.0,
        }

    def format_statistics(self):
        """Return a human-readable statistics summary."""
        s = self.statistics()
        lines = [
            f"员工总人数：{s['total']}",
            "部门人数占比（部门由员工编号前两位确定）：",
        ]
        for dept in sorted(s["departments"]):
            info = s["departments"][dept]
            lines.append(f"  部门 {dept}: {info['count']} 人 ({info['ratio']:.2f}%)")
        lines.append("参与积分分布：")
        lines.append(f"  最大值：{s['score_max']}")
        lines.append(f"  最小值：{s['score_min']}")
        lines.append(f"  平均值：{s['score_avg']:.2f}")
        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=True, limit=None):
        """Return the top records sorted by length of employment."""
        limit = limit or self.PREVIEW_LIMIT
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return [dict(e) for e in ordered[:limit]]

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        key = str(employee_id).strip()
        for emp in self._employees:
            if emp["employee_id"] == key:
                return dict(emp)
        return None

    @staticmethod
    def format_employee(emp, index=None):
        """Format one employee record as a single line of text."""
        prefix = f"{index:>3}. " if index is not None else "  "
        return (f"{prefix}姓名: {emp['name']} | 员工编号: {emp['employee_id']} | "
                f"部门: {emp['employee_id'][:2]} | 参与积分: {emp['score']} | "
                f"工龄(月): {emp['tenure']}")
