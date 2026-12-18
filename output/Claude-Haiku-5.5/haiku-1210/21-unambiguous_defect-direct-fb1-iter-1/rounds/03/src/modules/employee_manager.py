"""Employee list management: import, statistics, preview and query."""

from typing import Any, Dict, List, Optional

from utils.console import format_table
from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the employee list and provides management operations."""

    PREVIEW_SIZE = 10

    def __init__(self):
        self.employees: List[Dict[str, Any]] = []
        self._file_utils = FileUtils()

    def import_file(self, path: str) -> bool:
        """Import an employee list file. Returns True on success."""
        try:
            records = self._file_utils.parse_employee_file(path)
        except ValueError as exc:
            print(f"导入失败：{exc}")
            return False
        self.employees = records
        print(f"成功导入 {len(records)} 条员工记录。")
        self.print_summary()
        return True

    def has_employees(self) -> bool:
        return bool(self.employees)

    @staticmethod
    def department_of(employee_id: str) -> str:
        """Department is the first 2 digits of the employee ID."""
        return str(employee_id)[:2]

    def get_statistics(self) -> Dict[str, Any]:
        """Compute total, department headcount ratios and points distribution."""
        total = len(self.employees)
        dept_counts: Dict[str, int] = {}
        for emp in self.employees:
            dept = self.department_of(emp["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1

        departments = {
            dept: {"count": cnt, "ratio": (cnt / total) if total else 0.0}
            for dept, cnt in sorted(dept_counts.items())
        }

        scores = [emp["score"] for emp in self.employees]
        points = {
            "max": max(scores) if scores else 0,
            "min": min(scores) if scores else 0,
            "avg": (sum(scores) / len(scores)) if scores else 0.0,
        }
        return {"total": total, "departments": departments, "points": points}

    def print_summary(self) -> None:
        """Print summary statistics of the imported list."""
        if not self.has_employees():
            print("当前没有员工数据。")
            return
        stats = self.get_statistics()
        print("\n----- 名单统计信息 -----")
        print(f"员工总人数：{stats['total']}")
        print("\n部门人数及占比（部门为工号前两位）：")
        rows = [
            [dept, info["count"], f"{info['ratio'] * 100:.2f}%"]
            for dept, info in stats["departments"].items()
        ]
        print(format_table(["部门", "人数", "占比"], rows))
        points = stats["points"]
        print("\n参与积分分布：")
        print(f"  最高积分：{points['max']}")
        print(f"  最低积分：{points['min']}")
        print(f"  平均积分：{points['avg']:.2f}")
        print()

    def preview(self, descending: bool = False) -> List[Dict[str, Any]]:
        """Return and print the top 10 records sorted by length of employment."""
        if not self.has_employees():
            print("当前没有员工数据。")
            return []
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        top = ordered[: self.PREVIEW_SIZE]
        order_label = "降序" if descending else "升序"
        print(f"\n工龄排序（{order_label}）前 {len(top)} 条记录：")
        rows = [
            [i, e["name"], e["employee_id"], self.department_of(e["employee_id"]),
             e["score"], e["tenure"]]
            for i, e in enumerate(top, start=1)
        ]
        print(format_table(["序号", "姓名", "工号", "部门", "积分", "工龄(月)"], rows))
        return top

    def query_by_id(self, employee_id: str) -> Optional[Dict[str, Any]]:
        """Find an employee by exact employee ID and print the result."""
        emp_id = str(employee_id).strip()
        for emp in self.employees:
            if emp["employee_id"] == emp_id:
                print(
                    f"查询结果：姓名={emp['name']}，工号={emp['employee_id']}，"
                    f"部门={self.department_of(emp['employee_id'])}，"
                    f"积分={emp['score']}，工龄={emp['tenure']}个月"
                )
                return emp
        print(f"未找到工号为 '{emp_id}' 的员工。")
        return None
