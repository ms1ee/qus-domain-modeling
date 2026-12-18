"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_COUNT = 10

    def __init__(self):
        self.employees = []
        self.file_utils = FileUtils()

    def has_employees(self) -> bool:
        return bool(self.employees)

    def import_file(self, path: str) -> bool:
        """Import employees from a CSV/text file.

        Prints a Chinese error message and terminates the import on failure.
        """
        try:
            employees = self.file_utils.load_employees(path)
        except ValueError as exc:
            print(f"【导入失败】{exc}")
            print("导入已终止，请修正名单文件后重新导入。")
            return False

        self.employees = employees
        print(f"成功导入 {len(employees)} 条员工记录。")
        self.print_summary()
        return True

    @staticmethod
    def get_department(employee_id: str) -> str:
        return employee_id[:2]

    def print_summary(self):
        """Print total headcount, department ratios and points distribution."""
        if not self.employees:
            print("名单为空。")
            return

        total = len(self.employees)
        print("\n========== 名单统计信息 ==========")
        print(f"员工总人数: {total}")

        print("\n部门人数占比（部门代码为工号前两位）:")
        dept_counter = Counter(self.get_department(e["employee_id"]) for e in self.employees)
        for dept in sorted(dept_counter):
            count = dept_counter[dept]
            ratio = count / total * 100
            print(f"  部门 {dept}: {count} 人 ({ratio:.2f}%)")

        scores = [e["score"] for e in self.employees]
        print("\n参与积分分布:")
        print(f"  最大值: {max(scores)}")
        print(f"  最小值: {min(scores)}")
        print(f"  平均值: {sum(scores) / total:.2f}")
        print("=================================\n")

    def preview(self, descending: bool = False):
        """Show the top 10 records sorted by length of employment."""
        if not self.employees:
            print("名单为空。")
            return
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        order_text = "降序" if descending else "升序"
        print(f"\n按工龄{order_text}预览前 {min(self.PREVIEW_COUNT, len(ordered))} 条记录:")
        for idx, emp in enumerate(ordered[: self.PREVIEW_COUNT], 1):
            print(
                f"  {idx}. {emp['name']} | 工号 {emp['employee_id']} | "
                f"部门 {self.get_department(emp['employee_id'])} | "
                f"参与积分 {emp['score']} | 工龄 {emp['tenure']}个月"
            )
        print()

    def query_by_id(self, employee_id: str) -> dict | None:
        """Return the employee with the exact employee ID, or None."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None
