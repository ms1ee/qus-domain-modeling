"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import mean


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


HEADER_KEYWORDS = ("name", "姓名", "employee", "工号", "id", "points", "积分", "tenure", "工龄")


def get_department(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


class EmployeeManager:
    """Manages the employee list loaded from CSV/text files."""

    PREVIEW_LIMIT = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_file(self, path):
        """Import employees from file. Raises EmployeeImportError on failure."""
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError):
            raise EmployeeImportError("无法读取文件，请检查文件路径和编码。")
        self.employees = self.parse_lines(lines)
        return self.employees

    def parse_lines(self, lines):
        """Parse raw lines into employee dicts. Raises EmployeeImportError on invalid data."""
        numbered = [(i, line.strip()) for i, line in enumerate(lines, start=1) if line.strip()]
        if not numbered:
            raise EmployeeImportError("文件内容为空，导入终止。")

        first_no, first_text = numbered[0]
        if self._is_header(first_text):
            numbered = numbered[1:]
        if not numbered:
            raise EmployeeImportError("文件中没有员工数据，导入终止。")

        employees = []
        seen_ids = set()
        for line_no, text in numbered:
            fields = self._split_fields(text)
            if len(fields) < 4:
                raise EmployeeImportError(
                    f"第 {line_no} 行字段缺失（需要：姓名、工号、参与积分、工龄月数），导入终止。"
                )
            name, employee_id, score_text, tenure_text = fields[0], fields[1], fields[2], fields[3]
            if not name:
                raise EmployeeImportError(f"第 {line_no} 行姓名为空，导入终止。")
            if not employee_id or len(employee_id) < 2:
                raise EmployeeImportError(f"第 {line_no} 行工号格式不正确，导入终止。")
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行工号 {employee_id} 重复，导入终止。")
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第 {line_no} 行参与积分必须为整数，导入终止。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第 {line_no} 行工龄（月）必须为整数，导入终止。")
            if score < 0:
                raise EmployeeImportError(f"第 {line_no} 行参与积分不能为负数，导入终止。")
            if tenure < 0:
                raise EmployeeImportError(f"第 {line_no} 行工龄（月）不能为负数，导入终止。")

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    @staticmethod
    def _is_header(text):
        lowered = text.lower()
        return any(keyword in lowered for keyword in HEADER_KEYWORDS)

    @staticmethod
    def _split_fields(text):
        if "," in text:
            parts = text.split(",")
        elif "\t" in text:
            parts = text.split("\t")
        else:
            parts = text.split()
        return [part.strip() for part in parts]

    def get_statistics(self):
        """Return summary statistics, or None if no employees are loaded."""
        total = len(self.employees)
        if total == 0:
            return None
        counts = Counter(get_department(e["employee_id"]) for e in self.employees)
        departments = {dept: (count, count / total) for dept, count in sorted(counts.items())}
        scores = [e["score"] for e in self.employees]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": mean(scores),
        }

    def print_statistics(self):
        """Print summary statistics of the employee list."""
        stats = self.get_statistics()
        if stats is None:
            print("员工名单为空。")
            return
        print("\n========== 员工名单统计 ==========")
        print(f"总人数: {stats['total']}")
        print("部门人数占比（部门代码为工号前两位）:")
        for dept, (count, ratio) in stats["departments"].items():
            print(f"  部门 {dept}: {count} 人 ({ratio * 100:.2f}%)")
        print("参与积分分布:")
        print(f"  最大值: {stats['score_max']}")
        print(f"  最小值: {stats['score_min']}")
        print(f"  平均值: {stats['score_avg']:.2f}")

    def preview(self, order="desc"):
        """Return top 10 records sorted by tenure ('asc' or 'desc')."""
        if order not in ("asc", "desc"):
            raise ValueError("排序方式必须为 asc 或 desc。")
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=(order == "desc"))
        return ordered[:self.PREVIEW_LIMIT]

    def print_preview(self, order="desc"):
        """Print the preview table."""
        if not self.employees:
            print("员工名单为空，请先导入。")
            return
        rows = self.preview(order)
        label = "降序" if order == "desc" else "升序"
        print(f"\n========== 工龄{label}前 {len(rows)} 条记录 ==========")
        for index, emp in enumerate(rows, start=1):
            print(f"{index:>3}. {emp['name']} | 工号: {emp['employee_id']} | "
                  f"积分: {emp['score']} | 工龄(月): {emp['tenure']}")

    def query_by_id(self, employee_id):
        """Return the employee with exactly matching ID, or None."""
        target = (employee_id or "").strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None
