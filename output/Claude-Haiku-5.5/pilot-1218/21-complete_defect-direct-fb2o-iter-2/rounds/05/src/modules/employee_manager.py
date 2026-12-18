"""Employee list management: statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides statistics and queries."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee list. On error the previous list is kept."""
        self.employees = self.file_utils.read_employee_file(path)
        return self.employees

    def has_employees(self):
        return bool(self.employees)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def department_of(employee):
        return employee["employee_id"][:2]

    def department_ratios(self):
        """Return {department: (headcount, ratio)}; ratio is a fraction."""
        total = len(self.employees)
        counts = Counter(self.department_of(emp) for emp in self.employees)
        return {
            dept: (count, count / total if total else 0.0)
            for dept, count in counts.items()
        }

    def score_stats(self):
        """Return max, min and average participation points."""
        if not self.employees:
            return {"max": 0, "min": 0, "avg": 0.0}
        scores = [emp["score"] for emp in self.employees]
        return {
            "max": max(scores),
            "min": min(scores),
            "avg": sum(scores) / len(scores),
        }

    def print_statistics(self):
        if not self.employees:
            print("暂无员工数据。")
            return
        print("\n===== 名单统计 =====")
        print(f"员工总人数: {len(self.employees)}")
        print("部门人数占比:")
        for dept, (count, ratio) in sorted(self.department_ratios().items()):
            print(f"  部门 {dept}: {count} 人 ({ratio:.2%})")
        stats = self.score_stats()
        print(
            f"参与积分分布: 最大值 {stats['max']}, 最小值 {stats['min']}, "
            f"平均值 {stats['avg']:.2f}"
        )

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, descending=False):
        """Top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda emp: emp["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def query_by_id(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None

    @staticmethod
    def print_table(records, start_index=1):
        if not records:
            print("没有可显示的记录。")
            return
        print(f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'工龄(月)':<10}")
        for offset, emp in enumerate(records):
            print(
                f"{start_index + offset:<6}{emp['name']:<12}{emp['employee_id']:<12}"
                f"{emp['employee_id'][:2]:<6}{emp['score']:<8}{emp['tenure']:<10}"
            )
