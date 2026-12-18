import re

from utils.file_utils import FileUtils
from utils.formatting import format_table


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported. The message is in Chinese."""


class EmployeeManager:
    PREVIEW_SIZE = 10
    REQUIRED_FIELD_COUNT = 4

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self.employees = []

    # ------------------------------------------------------------------ import
    def import_file(self, path):
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"文件读取失败：{exc}，导入已终止。")
        self.employees = self.parse_lines(lines)
        return len(self.employees)

    def parse_lines(self, lines):
        records = []
        seen_ids = set()
        first_content_line = True
        for lineno, raw in enumerate(lines, start=1):
            line = raw.strip().lstrip("\ufeff").strip()
            if not line:
                continue
            fields = self._split_fields(line)
            if first_content_line:
                first_content_line = False
                if fields and fields[0].lower() in ("name", "姓名"):
                    continue  # header line

            if len(fields) != self.REQUIRED_FIELD_COUNT or any(f == "" for f in fields):
                raise EmployeeImportError(
                    f"第{lineno}行格式错误：必须包含姓名、员工编号、参与积分、在职月数四个字段，"
                    f"且字段不能缺失，导入已终止。"
                )
            name, emp_id, score_text, tenure_text = fields

            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{lineno}行员工编号格式错误：员工编号前两位必须为数字部门代码，导入已终止。"
                )
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行参与积分必须为整数，导入已终止。")
            if score < 0:
                raise EmployeeImportError(f"第{lineno}行参与积分不能为负数，导入已终止。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{lineno}行在职月数必须为整数，导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第{lineno}行在职月数不能为负数，导入已终止。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行员工编号 {emp_id} 重复，导入已终止。")
            seen_ids.add(emp_id)

            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return records

    @staticmethod
    def _split_fields(line):
        line = line.replace("，", ",")
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        elif ";" in line:
            parts = line.split(";")
        else:
            parts = line.split()
        return [p.strip() for p in parts]

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def compute_summary(self):
        total = len(self.employees)
        dept_counts = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            dept: {"count": count, "ratio": (count / total) if total else 0.0}
            for dept, count in dept_counts.items()
        }
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / len(scores)) if scores else 0.0,
        }

    def print_summary(self):
        summary = self.compute_summary()
        print("\n=== Employee Statistics ===")
        print(f"Total number of employees: {summary['total']}")
        print("Department headcount ratios:")
        rows = [
            [dept, info["count"], f"{info['ratio'] * 100:.2f}%"]
            for dept, info in sorted(summary["departments"].items())
        ]
        print(format_table(["Department", "Headcount", "Ratio"], rows))
        print(
            "Participation points: "
            f"max={summary['score_max']}, min={summary['score_min']}, "
            f"average={summary['score_avg']:.2f}"
        )
        print()

    def print_preview(self, descending=False):
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        ordered = ordered[:self.PREVIEW_SIZE]
        order_text = "descending" if descending else "ascending"
        print(f"\n=== Preview: top {len(ordered)} records by length of employment ({order_text}) ===")
        rows = [
            [i, e["name"], e["employee_id"], self.department_of(e["employee_id"]), e["score"], e["tenure"]]
            for i, e in enumerate(ordered, start=1)
        ]
        print(format_table(["#", "Name", "Employee ID", "Department", "Points", "Tenure (months)"], rows))
        print()

    def find_by_id(self, employee_id):
        employee_id = employee_id.strip()
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
