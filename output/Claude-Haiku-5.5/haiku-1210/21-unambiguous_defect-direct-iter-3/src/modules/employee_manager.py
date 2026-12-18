from collections import Counter

from utils.file_utils import FileUtils
from utils.stats import mean


class EmployeeImportError(Exception):
    """Raised when an employee list cannot be imported."""


class EmployeeManager:
    """Imports, summarizes, previews and queries the employee list."""

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = ("name", "employee", "points", "score", "tenure", "months",
                       "姓名", "工号", "积分", "在职")

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    @staticmethod
    def get_department(employee_id):
        return employee_id[:2]

    # ----- import --------------------------------------------------------
    def import_file(self, path):
        """Import an employee file. Returns the number of employees loaded."""
        import os

        if not os.path.isfile(path):
            raise EmployeeImportError(f"文件不存在：{path}")
        try:
            lines = self._file_utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"无法读取文件：{exc}") from exc
        employees = self.parse_lines(lines)
        if not employees:
            raise EmployeeImportError("文件中没有有效的员工记录。")
        self.employees = employees
        return len(employees)

    @staticmethod
    def _is_int(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    def _is_header(self, fields):
        if len(fields) < 3 or self._is_int(fields[2]):
            return False
        lowered = [f.lower() for f in fields]
        return any(k in f for f in lowered for k in self.HEADER_KEYWORDS)

    def parse_lines(self, lines):
        employees = []
        seen_ids = set()
        first_data_line = True
        for line_no, raw in enumerate(lines, start=1):
            line = raw.replace("\ufeff", "").replace("，", ",").strip()
            if not line or line.startswith("#"):
                continue
            if "\t" in line and "," not in line:
                fields = [f.strip() for f in line.split("\t")]
            else:
                fields = [f.strip() for f in line.split(",")]

            if first_data_line:
                first_data_line = False
                if self._is_header(fields):
                    continue

            if len(fields) != 4:
                raise EmployeeImportError(
                    f"第{line_no}行格式错误：应包含4个字段（姓名,工号,参与积分,在职月数），"
                    f"实际为{len(fields)}个字段。"
                )
            name, emp_id, score_text, tenure_text = fields
            if not name:
                raise EmployeeImportError(f"第{line_no}行缺少姓名字段。")
            if not emp_id:
                raise EmployeeImportError(f"第{line_no}行缺少工号字段。")
            if len(emp_id) < 2 or not emp_id[:2].isdigit():
                raise EmployeeImportError(
                    f"第{line_no}行工号格式错误：工号前两位必须为数字（用于识别部门）。"
                )
            if not score_text:
                raise EmployeeImportError(f"第{line_no}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeImportError(f"第{line_no}行缺少在职月数字段。")
            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行参与积分必须为整数：'{score_text}'。")
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeImportError(f"第{line_no}行在职月数必须为整数：'{tenure_text}'。")
            if score < 0:
                raise EmployeeImportError(f"第{line_no}行参与积分不能为负数。")
            if tenure < 0:
                raise EmployeeImportError(f"第{line_no}行在职月数不能为负数。")
            if emp_id in seen_ids:
                raise EmployeeImportError(f"第{line_no}行工号重复：{emp_id}。")
            seen_ids.add(emp_id)
            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    # ----- statistics ----------------------------------------------------
    def print_summary(self):
        emps = self.employees
        if not emps:
            print("No employees loaded.")
            return
        total = len(emps)
        print(f"\nTotal number of people: {total}")
        print("Department headcount ratios:")
        counts = Counter(self.get_department(e["employee_id"]) for e in emps)
        for dept in sorted(counts):
            c = counts[dept]
            print(f"  Dept {dept}: {c} ({c / total * 100:.1f}%)")
        scores = [e["score"] for e in emps]
        print("Participation points distribution:")
        print(f"  Maximum: {max(scores)}")
        print(f"  Minimum: {min(scores)}")
        print(f"  Average: {mean(scores):.2f}")

    # ----- preview / query -----------------------------------------------
    def preview(self, ascending=False):
        if not self.employees:
            print("No employees loaded.")
            return
        ranked = sorted(self.employees, key=lambda e: e["tenure"], reverse=not ascending)
        ranked = ranked[:self.PREVIEW_SIZE]
        order_text = "ascending" if ascending else "descending"
        print(f"\nTop {len(ranked)} records by length of employment ({order_text}):")
        self.print_table(ranked)

    def query(self, employee_id):
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                return emp
        return None

    def print_record(self, emp):
        print("\nEmployee record:")
        self.print_table([emp])

    @staticmethod
    def print_table(records):
        header = f"{'No.':<5}{'Name':<14}{'Employee ID':<14}{'Department':<12}{'Points':<9}{'Tenure(m)':<10}"
        print(header)
        print("-" * len(header))
        for i, e in enumerate(records, start=1):
            print(
                f"{i:<5}{e['name']:<14}{e['employee_id']:<14}"
                f"{EmployeeManager.get_department(e['employee_id']):<12}"
                f"{e['score']:<9}{e['tenure']:<10}"
            )
