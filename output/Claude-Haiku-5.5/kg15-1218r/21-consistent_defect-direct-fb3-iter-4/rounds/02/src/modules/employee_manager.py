"""Employee list import, statistics, preview and query."""

import csv

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


def _is_int(text: str) -> bool:
    try:
        int(text)
        return True
    except (TypeError, ValueError):
        return False


class EmployeeManager:
    """Manages the employee list used by the lottery."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees: list = []
        self._file_utils = FileUtils()

    # ----------------------------------------------------------------- import
    def import_file(self, path: str) -> int:
        """Import employees from a CSV or text file.

        Each record must contain: name, employee ID, participation points
        (integer) and length of employment in months (integer).
        Returns the number of imported employees.
        """
        try:
            text = self._file_utils.read_text(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}")
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}")

        lines = [(no, raw.strip()) for no, raw in enumerate(text.splitlines(), 1) if raw.strip()]
        if not lines:
            raise EmployeeImportError("文件内容为空")

        records = []
        seen_ids = set()
        first_line_no = lines[0][0]
        for lineno, line in lines:
            fields = self._split_line(line)

            # Optional header row, e.g. "name,employee_id,score,tenure"
            if (lineno == first_line_no and len(fields) >= 4
                    and not _is_int(fields[2]) and not _is_int(fields[3])):
                continue

            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段缺失：需要4个字段（姓名、工号、参与积分、工作年限），实际{len(fields)}个"
                )
            if len(fields) > 4:
                raise EmployeeImportError(
                    f"第{lineno}行字段数量不正确：需要4个字段，实际{len(fields)}个"
                )

            name, emp_id, score_text, tenure_text = fields
            if not name or not emp_id or not score_text or not tenure_text:
                raise EmployeeImportError(f"第{lineno}行存在缺失字段")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{lineno}行工号重复：{emp_id}")
            if not _is_int(score_text):
                raise EmployeeImportError(f"第{lineno}行参与积分必须为整数：{score_text}")
            if not _is_int(tenure_text) or int(tenure_text) < 0:
                raise EmployeeImportError(f"第{lineno}行工作年限必须为非负整数（月）：{tenure_text}")

            seen_ids.add(emp_id)
            records.append({
                "name": name,
                "employee_id": emp_id,
                "score": int(score_text),
                "tenure": int(tenure_text),
            })

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录")

        self.employees = records
        return len(records)

    @staticmethod
    def _split_line(line: str) -> list:
        if "," in line:
            row = next(csv.reader([line]))
            return [field.strip() for field in row]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    # ------------------------------------------------------------- statistics
    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def get_statistics(self) -> dict:
        """Return summary statistics of the loaded employees."""
        total = len(self.employees)
        dept_counts: dict = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        scores = [emp["score"] for emp in self.employees]
        return {
            "total": total,
            "departments": {
                dept: {"count": count, "ratio": count / total if total else 0.0}
                for dept, count in sorted(dept_counts.items())
            },
            "score_max": max(scores) if scores else None,
            "score_min": min(scores) if scores else None,
            "score_avg": (sum(scores) / total) if total else None,
        }

    def print_summary(self) -> None:
        """Print summary statistics of the loaded employees."""
        if not self.employees:
            print("没有已导入的员工数据。")
            return
        stats = self.get_statistics()
        print("\n----- Employee Statistics -----")
        print(f"Total employees: {stats['total']}")
        print("Department headcount ratios:")
        print(f"  {'Dept':<8}{'Count':<8}{'Ratio':<10}")
        for dept, info in stats["departments"].items():
            print(f"  {dept:<8}{info['count']:<8}{info['ratio'] * 100:>8.2f}%")
        print("Participation points distribution:")
        print(f"  Max: {stats['score_max']}")
        print(f"  Min: {stats['score_min']}")
        print(f"  Average: {stats['score_avg']:.2f}")

    # ----------------------------------------------------- preview and query
    def preview(self, order: str = "asc") -> list:
        """Return the top 10 records sorted by length of employment."""
        reverse = order.lower() == "desc"
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=reverse)
        return ordered[:self.PREVIEW_SIZE]

    def query(self, employee_id: str):
        """Return the employee with the given ID, or None if not found."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
