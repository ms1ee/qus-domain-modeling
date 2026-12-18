"""Employee list import, statistics, preview and query."""

import datetime

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported. Messages are in Chinese."""


class EmployeeManager:
    """Manages the imported employee list.

    Each employee is represented as a dict with the keys:
    "name", "employee_id", "score" (participation points), "tenure" (months).
    """

    PREVIEW_SIZE = 10

    def __init__(self):
        self._file_utils = FileUtils()
        self.employees = []
        self.source_file = None
        self.imported_at = None

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import a CSV/text employee file.

        Returns the number of imported employees. On any format problem an
        EmployeeImportError with a Chinese message is raised and the import
        is terminated (previously loaded data is kept unchanged).
        """
        path = path.strip().strip('"')
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"导入失败：找不到文件“{path}”，导入已终止。")
        except (OSError, ValueError):
            raise EmployeeImportError("导入失败：无法读取文件（编码或权限问题），导入已终止。")

        employees = []
        seen_ids = set()
        first_row = True
        for line_no, raw in enumerate(lines, start=1):
            text = raw.strip()
            if not text:
                continue
            fields = self._split_fields(text)
            if first_row:
                first_row = False
                # Optional header line: its points and tenure columns are labels.
                if len(fields) == 4 and not self._is_int(fields[2]) and not self._is_int(fields[3]):
                    continue
            employee = self._parse_row(fields, line_no, seen_ids)
            seen_ids.add(employee["employee_id"])
            employees.append(employee)

        if not employees:
            raise EmployeeImportError("导入失败：文件中没有有效的员工记录，导入已终止。")

        self.employees = employees
        self.source_file = path
        self.imported_at = datetime.datetime.now()
        return len(employees)

    @staticmethod
    def _split_fields(text):
        if "," in text:
            parts = text.split(",")
        elif "\t" in text:
            parts = text.split("\t")
        else:
            parts = text.split()
        return [part.strip() for part in parts]

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    @staticmethod
    def _parse_non_negative_int(text):
        try:
            value = int(text)
        except ValueError:
            return None
        return value if value >= 0 else None

    def _parse_row(self, fields, line_no, seen_ids):
        if len(fields) < 4:
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行缺少字段（需包含姓名、工号、参与积分、工龄月数），导入已终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行格式错误，字段数量超过 4 个，导入已终止。"
            )

        name, employee_id, points_text, tenure_text = fields
        if not name:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少姓名，导入已终止。")
        if not employee_id:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少工号，导入已终止。")
        if len(employee_id) < 2 or not employee_id.isalnum():
            raise EmployeeImportError(
                f"导入失败：第 {line_no} 行工号格式错误（至少 2 位字母或数字），导入已终止。"
            )
        if employee_id in seen_ids:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行工号 {employee_id} 重复，导入已终止。")
        if not points_text:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少参与积分，导入已终止。")
        points = self._parse_non_negative_int(points_text)
        if points is None:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行参与积分必须为非负整数，导入已终止。")
        if not tenure_text:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行缺少工龄（月数），导入已终止。")
        tenure = self._parse_non_negative_int(tenure_text)
        if tenure is None:
            raise EmployeeImportError(f"导入失败：第 {line_no} 行工龄（月数）必须为非负整数，导入已终止。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": points,
            "tenure": tenure,
        }

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def department_code(employee_id):
        """Department code is the first 2 characters of the employee ID."""
        return employee_id[:2]

    def is_loaded(self):
        return bool(self.employees)

    def _ensure_loaded(self):
        if not self.employees:
            raise RuntimeError("No employee list has been imported yet.")

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    def get_statistics(self):
        """Return summary statistics for the loaded employee list."""
        self._ensure_loaded()
        total = len(self.employees)
        counts = {}
        for employee in self.employees:
            code = self.department_code(employee["employee_id"])
            counts[code] = counts.get(code, 0) + 1

        departments = [
            {"code": code, "headcount": counts[code], "ratio": counts[code] / total}
            for code in sorted(counts)
        ]
        scores = [employee["score"] for employee in self.employees]
        points = {
            "max": max(scores),
            "min": min(scores),
            "average": sum(scores) / total,
        }
        return {"total": total, "departments": departments, "points": points}

    def display_statistics(self):
        """Print summary statistics of the loaded employee list."""
        stats = self.get_statistics()
        print("\n=== Employee List Summary ===")
        print(f"Source file : {self.source_file}")
        print(f"Imported at : {self.imported_at:%Y-%m-%d %H:%M:%S}")
        print(f"Total people: {stats['total']}")
        print("Department headcount ratios (code = first 2 digits of employee ID):")
        for dept in stats["departments"]:
            print(f"  {dept['code']}: {dept['headcount']} people ({dept['ratio'] * 100:.2f}%)")
        points = stats["points"]
        print("Participation points distribution:")
        print(f"  Maximum: {points['max']}")
        print(f"  Minimum: {points['min']}")
        print(f"  Average: {points['average']:.2f}")

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="desc"):
        """Return the top 10 records sorted by length of employment.

        order: "asc" for ascending, "desc" for descending.
        """
        self._ensure_loaded()
        if order not in ("asc", "desc"):
            raise ValueError("order must be 'asc' or 'desc'")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[: self.PREVIEW_SIZE]

    def display_preview(self, order="desc"):
        records = self.preview(order)
        label = "descending" if order == "desc" else "ascending"
        print(f"\n=== Preview: top {len(records)} by length of employment ({label}) ===")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:>2}. {employee['name']} | ID: {employee['employee_id']} | "
                f"Dept: {self.department_code(employee['employee_id'])} | "
                f"Points: {employee['score']} | Tenure: {employee['tenure']} months"
            )

    def query(self, employee_id):
        """Return the employee with the exact employee ID, or None."""
        self._ensure_loaded()
        target = employee_id.strip()
        for employee in self.employees:
            if employee["employee_id"] == target:
                return employee
        return None
