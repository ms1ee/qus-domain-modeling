"""Employee list management: statistics, preview and precise query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeManager:
    """Holds the imported employee list and provides views over it."""

    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None) -> None:
        self._file_utils = file_utils if file_utils is not None else FileUtils()
        self.employees = []

    def import_file(self, path: str) -> int:
        """Import the list; raises EmployeeFileError on invalid input."""
        self.employees = self._file_utils.read_employee_file(path)
        return len(self.employees)

    @staticmethod
    def department_of(employee_id: str) -> str:
        return str(employee_id)[:2]

    def summary(self) -> dict:
        total = len(self.employees)
        counts = Counter(self.department_of(e["employee_id"]) for e in self.employees)
        departments = {
            dept: {"count": cnt, "ratio": (cnt / total if total else 0.0)}
            for dept, cnt in sorted(counts.items())
        }
        scores = [e["score"] for e in self.employees]
        if scores:
            score_stats = {
                "max": max(scores),
                "min": min(scores),
                "avg": sum(scores) / len(scores),
            }
        else:
            score_stats = {"max": 0, "min": 0, "avg": 0.0}
        return {"total": total, "departments": departments, "score": score_stats}

    def print_summary(self) -> None:
        info = self.summary()
        print("------------------------------------------")
        print("名单统计 / Summary")
        print("------------------------------------------")
        print(f"总人数：{info['total']}")
        print("部门人数占比（工号前两位）：")
        for dept, data in info["departments"].items():
            print(f"  部门 {dept}: {data['count']} 人 ({data['ratio'] * 100:.2f}%)")
        s = info["score"]
        print(
            f"参与积分分布：最大值 {s['max']}，最小值 {s['min']}，平均值 {s['avg']:.2f}"
        )
        print("------------------------------------------")

    def preview(self, descending: bool = True) -> list:
        """Print and return the top 10 records sorted by length of employment."""
        ordered = sorted(self.employees, key=lambda e: e["tenure"], reverse=descending)
        top = ordered[: self.PREVIEW_SIZE]
        order_text = "降序" if descending else "升序"
        print(f"按工龄{order_text}预览（前 {len(top)} 条）：")
        print(f"{'No.':>4}  {'Name':<14} {'Employee ID':<12} {'Points':>8} {'Tenure(m)':>10}")
        for idx, emp in enumerate(top, 1):
            print(
                f"{idx:>4}  {str(emp['name']):<14} {str(emp['employee_id']):<12} "
                f"{emp['score']:>8} {emp['tenure']:>10}"
            )
        return top

    def query_by_id(self, employee_id: str):
        target = str(employee_id).strip()
        for emp in self.employees:
            if str(emp["employee_id"]) == target:
                return emp
        return None
