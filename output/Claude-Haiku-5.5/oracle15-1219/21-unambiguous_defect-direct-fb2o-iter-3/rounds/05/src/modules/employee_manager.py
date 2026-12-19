import csv
import os

from utils.console import format_table


class EmployeeFormatError(Exception):
    """Raised when the employee file is missing or malformed."""


HEADER_KEYWORDS = {"name", "姓名"}


class EmployeeManager:
    """Imports, stores, summarizes and queries the employee list."""

    def __init__(self):
        self.employees = []

    # ------------------------------------------------------------------ import
    def load_file(self, path):
        if not path or not os.path.isfile(path):
            raise EmployeeFormatError("错误：找不到指定的员工名单文件，导入已终止。")
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                lines = handle.read().splitlines()
        except UnicodeDecodeError:
            raise EmployeeFormatError("错误：文件编码无法识别，请使用 UTF-8 编码保存，导入已终止。")
        except OSError as exc:
            raise EmployeeFormatError(f"错误：无法读取文件（{exc}），导入已终止。")
        self.employees = self.parse_lines(lines)
        return list(self.employees)

    def parse_lines(self, lines):
        """Parse lines of the form: name, employee_id, points, tenure_months."""
        records = []
        seen_ids = set()
        first_data_line = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line, line_no)

            if first_data_line:
                first_data_line = False
                if fields and fields[0].lower() in HEADER_KEYWORDS:
                    continue  # optional header row

            if len(fields) < 4 or any(f == "" for f in fields[:4]):
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行字段缺失，每条记录必须包含 姓名、工号、参与积分、工龄（月）四个字段，导入已终止。"
                )
            if len(fields) > 4:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行格式不正确，字段数量超过四个，导入已终止。"
                )

            name, emp_id, score_text, tenure_text = fields

            if not emp_id.isdigit() or len(emp_id) < 2:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行工号格式不正确，工号必须为至少两位的数字，导入已终止。"
                )
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行参与积分必须为整数，导入已终止。"
                )
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行工龄必须为整数（月），导入已终止。"
                )
            if score < 0 or tenure < 0:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行积分或工龄不能为负数，导入已终止。"
                )
            if emp_id in seen_ids:
                raise EmployeeFormatError(
                    f"错误：第 {line_no} 行工号 {emp_id} 重复，导入已终止。"
                )
            seen_ids.add(emp_id)

            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeFormatError("错误：文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split_fields(line, line_no):
        try:
            if "\t" in line:
                parts = next(csv.reader([line], delimiter="\t"))
            elif "," in line:
                parts = next(csv.reader([line], delimiter=","))
            else:
                parts = line.split()
        except csv.Error:
            raise EmployeeFormatError(f"错误：第 {line_no} 行格式不正确，导入已终止。")
        return [p.strip() for p in parts]

    # --------------------------------------------------------------- statistics
    def get_statistics(self):
        total = len(self.employees)
        dept_counts = {}
        for emp in self.employees:
            dept = emp["employee_id"][:2]
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        dept_ratios = {d: (c / total if total else 0.0) for d, c in sorted(dept_counts.items())}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_statistics(self):
        stats = self.get_statistics()
        print("\n-- Employee Statistics --")
        print(f"Total number of people: {stats['total']}")
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        rows = [
            [dept, str(stats["department_counts"][dept]), f"{ratio * 100:.2f}%"]
            for dept, ratio in stats["department_ratios"].items()
        ]
        for line in format_table(["Department", "Headcount", "Ratio"], rows):
            print("  " + line)
        print("Participation points distribution:")
        print(f"  Maximum: {stats['score_max']}")
        print(f"  Minimum: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")
        print()

    # ------------------------------------------------------------------ preview
    def preview(self, ascending=True, limit=10):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def print_preview(self, ascending=True):
        records = self.preview(ascending=ascending)
        order_label = "ascending" if ascending else "descending"
        print(f"\n-- Top {len(records)} records by length of employment ({order_label}) --")
        self._print_rows(records)
        print()

    # -------------------------------------------------------------------- query
    def find_by_id(self, employee_id):
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def print_query(self, employee_id):
        emp = self.find_by_id(employee_id)
        if emp is None:
            print(f"No employee found with ID: {str(employee_id).strip()}")
            return
        self._print_rows([emp])

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _print_rows(records):
        headers = ["#", "Name", "Employee ID", "Department", "Points", "Tenure(months)"]
        rows = [
            [str(i), e["name"], e["employee_id"], e["employee_id"][:2], str(e["score"]), str(e["tenure"])]
            for i, e in enumerate(records, 1)
        ]
        for line in format_table(headers, rows):
            print("  " + line)
