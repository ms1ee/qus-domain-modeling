"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils, extract_department


class EmployeeManager:
    """Holds the imported employee list and provides management functions."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    def import_from_file(self, path):
        """Import employees from a CSV/text file.

        Raises FileNotFoundError or ValueError with a Chinese message on failure.
        On failure the existing list is left untouched.
        Returns the number of imported employees.
        """
        records = self._file_utils.read_employee_file(path)
        self.employees = records
        return len(records)

    def get_statistics(self):
        """Compute summary statistics for the employee list."""
        total = len(self.employees)
        if total == 0:
            return None

        dept_counter = Counter(extract_department(e["employee_id"]) for e in self.employees)
        dept_ratios = {
            dept: (count, count / total) for dept, count in sorted(dept_counter.items())
        }

        scores = [e["score"] for e in self.employees]
        score_stats = {
            "max": max(scores),
            "min": min(scores),
            "average": sum(scores) / total,
        }

        return {
            "total": total,
            "department_ratios": dept_ratios,
            "score_stats": score_stats,
        }

    def display_statistics(self):
        """Print the summary statistics of the employee list."""
        stats = self.get_statistics()
        if stats is None:
            print("员工名单为空，请先导入名单。")
            return

        print("\n========== 员工名单统计 ==========")
        print(f"总人数：{stats['total']}")
        print("部门人数及占比（工号前两位为部门代码）：")
        for dept, (count, ratio) in stats["department_ratios"].items():
            print(f"  部门 {dept}：{count} 人，占比 {ratio * 100:.2f}%")
        score_stats = stats["score_stats"]
        print("参与积分分布：")
        print(f"  最大值：{score_stats['max']}")
        print(f"  最小值：{score_stats['min']}")
        print(f"  平均值：{score_stats['average']:.2f}")
        print("==================================\n")

    def preview(self, descending=False):
        """Return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def display_preview(self, descending=False):
        """Print the preview of top 10 records sorted by tenure."""
        if not self.employees:
            print("员工名单为空，请先导入名单。")
            return
        order_text = "降序" if descending else "升序"
        print(f"\n---------- 在职月数预览（前10条，{order_text}） ----------")
        print(f"{'序号':<4}{'姓名':<12}{'工号':<12}{'积分':<8}{'在职月数':<8}")
        for index, emp in enumerate(self.preview(descending), start=1):
            print(f"{index:<4}{emp['name']:<12}{emp['employee_id']:<12}{emp['score']:<8}{emp['tenure']:<8}")
        print("-" * 56 + "\n")

    def query_by_id(self, employee_id):
        """Return the employee with the exact given ID, or None if not found."""
        target = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == target:
                return emp
        return None

    def display_query(self, employee_id):
        """Print the result of an employee ID query."""
        emp = self.query_by_id(employee_id)
        if emp is None:
            print(f"未找到工号为 {employee_id} 的员工。")
            return
        print("\n---------- 员工信息 ----------")
        print(f"姓名：{emp['name']}")
        print(f"工号：{emp['employee_id']}")
        print(f"部门：{extract_department(emp['employee_id'])}")
        print(f"参与积分：{emp['score']}")
        print(f"在职月数：{emp['tenure']}")
        print("------------------------------\n")
