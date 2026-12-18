"""Employee list import, statistics, preview and query."""
import csv
from collections import Counter


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. The message is in Chinese."""


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    PREVIEW_SIZE = 10

    def __init__(self):
        self._employees = []

    @property
    def employees(self):
        return list(self._employees)

    def import_file(self, path):
        """Import an employee CSV/text file. Raises EmployeeImportError on failure."""
        try:
            with open(path, "r", encoding="utf-8-sig") as handle:
                content = handle.read()
        except FileNotFoundError:
            raise EmployeeImportError(f"错误：找不到文件 '{path}'，导入已终止。")
        except UnicodeDecodeError:
            raise EmployeeImportError("错误：文件编码无法识别，请使用 UTF-8 编码保存，导入已终止。")
        except OSError as exc:
            raise EmployeeImportError(f"错误：无法读取文件（{exc}），导入已终止。")
        employees = self.parse_text(content)
        self._employees = employees
        return self.employees

    def parse_text(self, content):
        """Parse CSV/text content into a list of employee dicts."""
        rows = []
        for lineno, raw in enumerate(content.splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            rows.append((lineno, line))
        if not rows:
            raise EmployeeImportError("错误：文件中没有任何员工数据，导入已终止。")

        first_fields = self._split_fields(rows[0][1])
        if first_fields and first_fields[0].lower() in ("name", "姓名"):
            rows = rows[1:]
        if not rows:
            raise EmployeeImportError("错误：文件中没有任何员工数据，导入已终止。")

        employees = []
        seen_ids = set()
        for lineno, line in rows:
            fields = self._split_fields(line)
            if len(fields) < 4 or any(f == "" for f in fields[:4]):
                raise EmployeeImportError(
                    f"错误：第{lineno}行缺少必要字段（姓名、工号、参与积分、工龄），导入已终止。")
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"错误：第{lineno}行字段数量不正确（应为4个字段），导入已终止。")
            name, employee_id, score_text, tenure_text = fields
            if len(employee_id) < 2 or not employee_id[:2].isdigit():
                raise EmployeeImportError(
                    f"错误：第{lineno}行工号格式不正确（前两位应为数字部门代码），导入已终止。")
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"错误：第{lineno}行参与积分必须为整数，导入已终止。")
            if score < 0:
                raise EmployeeImportError(f"错误：第{lineno}行参与积分不能为负数，导入已终止。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"错误：第{lineno}行工龄必须为整数（月），导入已终止。")
            if tenure < 0:
                raise EmployeeImportError(f"错误：第{lineno}行工龄不能为负数，导入已终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"错误：第{lineno}行工号 {employee_id} 重复，导入已终止。")
            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            fields = next(csv.reader([line]))
        elif "\t" in line:
            fields = line.split("\t")
        elif ";" in line:
            fields = line.split(";")
        else:
            fields = line.split()
        return [field.strip() for field in fields]

    def summarize(self, employees):
        """Return summary statistics for the given employees."""
        total = len(employees)
        if total == 0:
            return {"total": 0, "departments": [], "score_max": 0,
                    "score_min": 0, "score_avg": 0.0}
        dept_counts = Counter(get_department(e["employee_id"]) for e in employees)
        departments = [(dept, count, count / total) for dept, count in sorted(dept_counts.items())]
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def preview(self, employees, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:self.PREVIEW_SIZE]

    def query_by_id(self, employees, employee_id):
        """Find an employee by exact employee ID. Returns a dict or None."""
        target = str(employee_id).strip()
        for employee in employees:
            if employee["employee_id"] == target:
                return dict(employee)
        return None
