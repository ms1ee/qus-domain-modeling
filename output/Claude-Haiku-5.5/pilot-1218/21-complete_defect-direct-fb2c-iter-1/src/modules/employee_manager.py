"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeFormatError(Exception):
    """Raised when the employee file is missing fields or is malformed."""


class EmployeeManager:
    """Handles employee list import and inspection."""

    PREVIEW_SIZE = 10
    HEADER_KEYWORDS = (
        "name", "employee", "id", "score", "points", "tenure", "months",
        "姓名", "工号", "积分", "工龄", "员工",
    )

    def __init__(self):
        self.employees = []
        self._file_utils = FileUtils()

    # ------------------------------------------------------------------
    # Import
    # ------------------------------------------------------------------
    def import_file(self, path):
        """Import an employee CSV/text file. Raises EmployeeFormatError on failure."""
        try:
            text = self._file_utils.read_text(path)
        except OSError as error:
            raise EmployeeFormatError(f"无法读取文件：{error}") from error
        self.employees = self.parse_text(text)
        return list(self.employees)

    def parse_text(self, text):
        """Parse text content with lines of: name, employee_id, points, tenure_months."""
        employees = []
        seen_ids = set()
        first_line = True

        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            line = raw_line.strip()
            if not line:
                continue

            fields = self._split_fields(line)
            if first_line:
                first_line = False
                if self._is_header(fields):
                    continue

            if len(fields) < 4 or any(not field for field in fields[:4]):
                raise EmployeeFormatError(
                    f"第{line_no}行格式错误：字段缺失（需要包含 姓名、工号、参与积分、工龄 四个字段）。导入已终止。"
                )

            name, employee_id, score_text, tenure_text = fields[:4]

            if len(employee_id) < 2:
                raise EmployeeFormatError(
                    f"第{line_no}行格式错误：工号 '{employee_id}' 长度不足（至少需要2位用于解析部门）。导入已终止。"
                )
            if employee_id in seen_ids:
                raise EmployeeFormatError(
                    f"第{line_no}行错误：工号 '{employee_id}' 重复。导入已终止。"
                )

            score = self._parse_non_negative_int(score_text, "参与积分", line_no)
            tenure = self._parse_non_negative_int(tenure_text, "工龄（月）", line_no)

            seen_ids.add(employee_id)
            employees.append({
                "name": name,
                "employee_id": employee_id,
                "score": score,
                "tenure": tenure,
            })

        if not employees:
            raise EmployeeFormatError("文件中没有有效的员工数据。导入已终止。")
        return employees

    @staticmethod
    def _split_fields(line):
        if "," in line:
            parts = line.split(",")
        elif "\t" in line:
            parts = line.split("\t")
        else:
            parts = line.split()
        return [part.strip() for part in parts]

    def _is_header(self, fields):
        joined = "".join(fields).lower()
        if not any(keyword in joined for keyword in self.HEADER_KEYWORDS):
            return False
        if len(fields) < 3:
            return True
        return not self._is_integer(fields[2])

    @staticmethod
    def _is_integer(text):
        try:
            int(text)
            return True
        except ValueError:
            return False

    @staticmethod
    def _parse_non_negative_int(text, field_label, line_no):
        try:
            value = int(text)
        except ValueError as error:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：{field_label} '{text}' 不是整数。导入已终止。"
            ) from error
        if value < 0:
            raise EmployeeFormatError(
                f"第{line_no}行格式错误：{field_label} 不能为负数。导入已终止。"
            )
        return value

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------
    @staticmethod
    def department_of(employee_id):
        """Department code is the first two digits of the employee ID."""
        return employee_id[:2]

    def get_summary(self, employees=None):
        """Return summary statistics for the employee list."""
        records = self.employees if employees is None else employees
        total = len(records)
        if total == 0:
            return {
                "total": 0,
                "dept_counts": {},
                "dept_ratios": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }

        dept_counts = Counter(self.department_of(e["employee_id"]) for e in records)
        dept_ratios = {dept: count / total for dept, count in sorted(dept_counts.items())}
        scores = [e["score"] for e in records]
        return {
            "total": total,
            "dept_counts": dict(sorted(dept_counts.items())),
            "dept_ratios": dept_ratios,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def print_summary(self, employees=None):
        """Print summary statistics for the employee list."""
        summary = self.get_summary(employees)
        print("\n=== 员工名单统计 ===")
        print(f"员工总人数：{summary['total']}")
        if summary["total"] == 0:
            print("（暂无数据）")
            return
        print("部门人数占比（工号前两位）：")
        for dept, ratio in summary["dept_ratios"].items():
            count = summary["dept_counts"][dept]
            print(f"  部门 {dept}：{count} 人，占比 {ratio:.2%}")
        print("参与积分分布：")
        print(f"  最大值：{summary['score_max']}")
        print(f"  最小值：{summary['score_min']}")
        print(f"  平均值：{summary['score_avg']:.2f}")

    # ------------------------------------------------------------------
    # Preview and query
    # ------------------------------------------------------------------
    def preview(self, order="asc", employees=None):
        """Return top 10 records sorted by tenure. order: 'asc' or 'desc'."""
        records = self.employees if employees is None else employees
        descending = order == "desc"
        ordered = sorted(records, key=lambda e: e["tenure"], reverse=descending)
        return ordered[: self.PREVIEW_SIZE]

    def print_preview(self, order="asc", employees=None):
        """Print the top 10 records sorted by tenure."""
        label = "升序" if order == "asc" else "降序"
        rows = self.preview(order, employees)
        print(f"\n=== 名单预览（按工龄{label}，前{self.PREVIEW_SIZE}条）===")
        self._print_table(rows)

    def query(self, employee_id, employees=None):
        """Return the employee record with the exact employee ID, or None."""
        records = self.employees if employees is None else employees
        target = str(employee_id).strip()
        for record in records:
            if record["employee_id"] == target:
                return dict(record)
        return None

    def print_query(self, employee_id, employees=None):
        """Print the result of an employee ID query."""
        record = self.query(employee_id, employees)
        if record is None:
            print(f"未找到工号为 '{employee_id}' 的员工。")
            return
        print("\n=== 查询结果 ===")
        self._print_table([record], start_index=1)

    @staticmethod
    def _print_table(rows, start_index=1):
        header = f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<8}{'积分':<10}{'工龄(月)'}"
        print(header)
        print("-" * 60)
        if not rows:
            print("（无数据）")
            return
        for index, record in enumerate(rows, start=start_index):
            print(
                f"{index:<6}{record['name']:<12}{record['employee_id']:<12}"
                f"{record['employee_id'][:2]:<8}{record['score']:<10}{record['tenure']}"
            )
