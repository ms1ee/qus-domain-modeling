"""Employee list import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list file is missing fields or malformed."""


class EmployeeManager:
    """Handles employee list import and management."""

    HEADER_NAME_TOKENS = {"name", "姓名"}
    HEADER_SCORE_TOKENS = {"score", "points", "积分", "参与积分"}

    def __init__(self):
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------ import
    def import_from_file(self, path):
        """Import employees from a CSV/TXT file.

        Each record: name, employee ID, participation points (int), tenure in months (int).
        Fields may be separated by commas, tabs or whitespace.
        Raises EmployeeImportError on any invalid record.
        """
        try:
            lines = self._file_utils.read_lines(path)
        except FileNotFoundError:
            raise EmployeeImportError(f"文件不存在：{path}，导入已终止。")

        employees = []
        seen_ids = set()
        first_record = True

        for line_no, raw in enumerate(lines, start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue

            fields = self._split_fields(line)

            if first_record:
                first_record = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4 or any(field == "" for field in fields):
                raise EmployeeImportError(
                    f"第 {line_no} 行缺少字段或格式不正确"
                    "（需要：姓名、工号、参与积分、在职月数），导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields

            if len(employee_id) < 2:
                raise EmployeeImportError(
                    f"第 {line_no} 行工号格式不正确（工号至少需要 2 位，用于解析部门），导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeImportError(f"第 {line_no} 行工号重复：{employee_id}，导入已终止。")

            score = self._parse_non_negative_int(score_text)
            if score is None:
                raise EmployeeImportError(
                    f"第 {line_no} 行参与积分必须为非负整数，导入已终止。"
                )

            tenure = self._parse_non_negative_int(tenure_text)
            if tenure is None:
                raise EmployeeImportError(
                    f"第 {line_no} 行在职月数必须为非负整数，导入已终止。"
                )

            seen_ids.add(employee_id)
            employees.append(
                {
                    "name": name,
                    "employee_id": employee_id,
                    "score": score,
                    "tenure": tenure,
                }
            )

        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录，导入已终止。")
        return employees

    def _split_fields(self, line):
        if "," in line:
            return [field.strip() for field in line.split(",")]
        if "\t" in line:
            return [field.strip() for field in line.split("\t")]
        return line.split()

    def _is_header(self, fields):
        if not fields:
            return False
        first = fields[0].strip().lower()
        if first in self.HEADER_NAME_TOKENS:
            return True
        if len(fields) >= 3 and fields[2].strip().lower() in self.HEADER_SCORE_TOKENS:
            return True
        return False

    @staticmethod
    def _parse_non_negative_int(text):
        try:
            value = int(text)
        except (TypeError, ValueError):
            return None
        if value < 0:
            return None
        return value

    # ------------------------------------------------------------------ statistics
    @staticmethod
    def department_of(employee_id):
        return employee_id[:2]

    def compute_statistics(self, employees):
        total = len(employees)
        dept_counts = Counter(self.department_of(e["employee_id"]) for e in employees)
        dept_ratios = {
            dept: (count / total if total else 0.0) for dept, count in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in employees]
        return {
            "total": total,
            "department_counts": dict(sorted(dept_counts.items())),
            "department_ratios": dept_ratios,
            "score_max": max(scores) if scores else 0,
            "score_min": min(scores) if scores else 0,
            "score_avg": (sum(scores) / total) if total else 0.0,
        }

    def print_statistics(self, employees):
        stats = self.compute_statistics(employees)
        print("\n----- 名单统计信息 -----")
        print(f"员工总人数：{stats['total']}")
        print("部门人数占比（工号前两位）：")
        for dept, count in stats["department_counts"].items():
            ratio = stats["department_ratios"][dept] * 100
            print(f"  部门 {dept}：{count} 人（{ratio:.2f}%）")
        print("参与积分分布：")
        print(f"  最大值：{stats['score_max']}")
        print(f"  最小值：{stats['score_min']}")
        print(f"  平均值：{stats['score_avg']:.2f}")
        print("-------------------------")

    # ------------------------------------------------------------------ preview / query
    def preview(self, employees, descending=False, limit=10):
        ordered = sorted(employees, key=lambda e: e["tenure"], reverse=descending)
        return ordered[:limit]

    def print_preview(self, employees, descending=False, limit=10):
        order_text = "降序" if descending else "升序"
        records = self.preview(employees, descending=descending, limit=limit)
        print(f"\n----- 预览：按在职月数{order_text}（前 {len(records)} 条）-----")
        self._print_table(records)

    def find_by_id(self, employees, employee_id):
        for employee in employees:
            if employee["employee_id"] == employee_id:
                return employee
        return None

    def print_employee(self, employee):
        print("\n----- 员工信息 -----")
        self._print_table([employee])

    def _print_table(self, records):
        if not records:
            print("（无记录）")
            return
        print(f"{'序号':>4}  {'姓名':<12} {'工号':<12} {'部门':<6} {'积分':>8} {'在职(月)':>10}")
        for index, employee in enumerate(records, start=1):
            print(
                f"{index:>4}  {employee['name']:<12} {employee['employee_id']:<12} "
                f"{self.department_of(employee['employee_id']):<6} "
                f"{employee['score']:>8} {employee['tenure']:>10}"
            )
