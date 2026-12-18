"""Employee list import, summary statistics, preview and query."""

import re


class ImportFormatError(Exception):
    """Raised when the employee file is missing fields or is malformed."""


FIELD_COUNT = 4
FIELD_LABELS = ("姓名", "工号", "参与积分", "在职月数")
HEADER_TOKENS = ("name", "姓名")


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    def __init__(self):
        self._employees = []

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    # ------------------------------------------------------------------ #
    # Import
    # ------------------------------------------------------------------ #
    def load_file(self, path):
        """Load employees from a CSV/text file.

        Raises ImportFormatError (with a Chinese message) on any format problem,
        and OSError if the file cannot be read. On failure the previously loaded
        list is kept unchanged.
        """
        content = self._read_file(path)
        employees = self.parse_content(content)
        self._employees = employees
        return list(employees)

    @staticmethod
    def _read_file(path):
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                return handle.read()
        except UnicodeDecodeError:
            with open(path, "r", encoding="gbk") as handle:
                return handle.read()

    def parse_content(self, content):
        """Parse raw text content into a list of employee dictionaries."""
        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw_line in enumerate(content.splitlines(), start=1):
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_line(line)

            if first_record:
                first_record = False
                if fields and fields[0].lower() in HEADER_TOKENS:
                    continue  # header line

            if len(fields) != FIELD_COUNT:
                raise ImportFormatError(
                    f"第{line_no}行格式错误：每行应包含{FIELD_COUNT}个字段"
                    f"（姓名、工号、参与积分、在职月数），当前为{len(fields)}个字段。导入已终止。"
                )

            name, emp_id, score_text, tenure_text = fields

            if not name:
                raise ImportFormatError(f"第{line_no}行缺少“姓名”字段。导入已终止。")
            if not emp_id:
                raise ImportFormatError(f"第{line_no}行缺少“工号”字段。导入已终止。")
            if not re.fullmatch(r"\d{2,}", emp_id):
                raise ImportFormatError(
                    f"第{line_no}行工号格式不正确：工号必须为至少2位数字。导入已终止。"
                )
            if emp_id in seen_ids:
                raise ImportFormatError(f"第{line_no}行工号“{emp_id}”重复。导入已终止。")

            score = self._parse_non_negative_int(score_text, FIELD_LABELS[2], line_no)
            tenure = self._parse_non_negative_int(tenure_text, FIELD_LABELS[3], line_no)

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
            raise ImportFormatError("文件中没有有效的员工记录。导入已终止。")
        return employees

    @staticmethod
    def _split_line(line):
        line = line.replace("，", ",")
        if "," in line:
            return [part.strip() for part in line.split(",")]
        if "\t" in line:
            return [part.strip() for part in line.split("\t")]
        return line.split()

    @staticmethod
    def _parse_non_negative_int(text, label, line_no):
        if not text:
            raise ImportFormatError(f"第{line_no}行缺少“{label}”字段。导入已终止。")
        if not re.fullmatch(r"\d+", text):
            raise ImportFormatError(
                f"第{line_no}行“{label}”必须为非负整数（当前为“{text}”）。导入已终止。"
            )
        return int(text)

    # ------------------------------------------------------------------ #
    # Statistics
    # ------------------------------------------------------------------ #
    @staticmethod
    def get_department(employee_id):
        """Department code is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def compute_summary(self):
        total = len(self._employees)
        dept_counts = {}
        for emp in self._employees:
            dept = self.get_department(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        dept_ratios = {
            dept: count / total for dept, count in sorted(dept_counts.items())
        } if total else {}
        scores = [emp["score"] for emp in self._employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_summary(self):
        if not self._employees:
            print("No employees loaded.")
            return
        summary = self.compute_summary()
        print("\n=== Employee Summary ===")
        print(f"Total number of people: {summary['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept, count in summary["department_counts"].items():
            ratio = summary["department_ratios"][dept] * 100
            print(f"  Dept {dept}: {count} person(s), {ratio:.2f}%")
        print("Participation points distribution:")
        print(f"  Maximum: {summary['score_max']}")
        print(f"  Minimum: {summary['score_min']}")
        print(f"  Average: {summary['score_avg']:.2f}")
        print()

    # ------------------------------------------------------------------ #
    # Preview and query
    # ------------------------------------------------------------------ #
    def preview(self, descending=False, limit=10):
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def print_preview(self, descending=False):
        rows = self.preview(descending=descending)
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Preview: top {len(rows)} by length of employment ({order_text}) ===")
        if not rows:
            print("No employees loaded.")
            return
        headers = ["#", "Name", "Employee ID", "Dept", "Points", "Tenure(months)"]
        table = []
        for index, emp in enumerate(rows, start=1):
            table.append(
                [
                    str(index),
                    emp["name"],
                    emp["employee_id"],
                    self.get_department(emp["employee_id"]),
                    str(emp["score"]),
                    str(emp["tenure"]),
                ]
            )
        self._print_table(headers, table)
        print()

    def find_by_id(self, employee_id):
        for emp in self._employees:
            if emp["employee_id"] == str(employee_id).strip():
                return emp
        return None

    def print_employee(self, emp):
        print("\n=== Employee Record ===")
        print(f"Name: {emp['name']}")
        print(f"Employee ID: {emp['employee_id']}")
        print(f"Department: {self.get_department(emp['employee_id'])}")
        print(f"Participation points: {emp['score']}")
        print(f"Length of employment: {emp['tenure']} month(s)")
        print()

    @staticmethod
    def _print_table(headers, rows):
        widths = [len(h) for h in headers]
        for row in rows:
            for i, cell in enumerate(row):
                widths[i] = max(widths[i], len(cell))
        line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
        print(line)
        print("-" * len(line))
        for row in rows:
            print("  ".join(cell.ljust(widths[i]) for i, cell in enumerate(row)))
