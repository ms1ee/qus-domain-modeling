"""Employee list import, statistics, preview and query."""

from utils.file_utils import FileUtils


class EmployeeImportError(Exception):
    """Raised when the employee list cannot be imported."""


FIELD_LABELS = ("姓名", "工号", "参与积分", "工龄")
HEADER_NAMES = {"name", "姓名"}
HEADER_IDS = {"employee_id", "employee id", "id", "工号"}


def department_of(employee_id):
    """Department code: the first 2 digits of the employee ID."""
    return str(employee_id)[:2]


class EmployeeManager:
    """Manages the loaded employee list."""

    def __init__(self):
        self._employees = []

    @property
    def employees(self):
        """Return a shallow copy of the employee list."""
        return list(self._employees)

    def has_employees(self):
        return bool(self._employees)

    # ------------------------------------------------------------------ import
    def import_file(self, path, file_utils=None):
        """Import an employee file. Raises EmployeeImportError on any problem."""
        utils = file_utils or FileUtils()
        try:
            lines = utils.read_lines(path)
        except (OSError, ValueError) as exc:
            raise EmployeeImportError(f"读取文件失败：{exc}。导入终止。") from exc
        return self.import_lines(lines)

    def import_lines(self, lines):
        """Parse lines in the format: name,employee_id,points,tenure_months."""
        rows = [(number, line.strip()) for number, line in enumerate(lines, 1) if line.strip()]
        if rows and self._is_header(rows[0][1]):
            rows = rows[1:]

        records = []
        seen_ids = set()
        for line_no, text in rows:
            record = self._parse_line(line_no, text)
            if record["employee_id"] in seen_ids:
                raise EmployeeImportError(
                    f"第{line_no}行：工号 {record['employee_id']} 重复。导入终止。"
                )
            seen_ids.add(record["employee_id"])
            records.append(record)

        if not records:
            raise EmployeeImportError("文件中没有有效的员工记录。导入终止。")
        self._employees = records
        return len(records)

    def _is_header(self, text):
        fields = [f.strip().lower() for f in self._split(text)]
        if len(fields) < 2:
            return False
        return fields[0] in HEADER_NAMES and fields[1] in HEADER_IDS

    @staticmethod
    def _split(text):
        return text.replace("，", ",").replace("\t", ",").split(",")

    def _parse_line(self, line_no, text):
        fields = [f.strip() for f in self._split(text)]
        if len(fields) < 4:
            missing = FIELD_LABELS[len(fields):]
            raise EmployeeImportError(
                f"第{line_no}行缺少字段：{'、'.join(missing)}。导入终止。"
            )
        if len(fields) > 4:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：应仅包含4个字段（姓名、工号、参与积分、工龄），"
                f"实际为{len(fields)}个字段。导入终止。"
            )
        for label, value in zip(FIELD_LABELS, fields):
            if not value:
                raise EmployeeImportError(f"第{line_no}行缺少字段：{label}。导入终止。")

        name, employee_id, score_text, tenure_text = fields

        if len(employee_id) < 2 or not employee_id.isdigit():
            raise EmployeeImportError(
                f"第{line_no}行格式错误：工号 '{employee_id}' 必须为至少2位的数字。导入终止。"
            )
        try:
            score = int(score_text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：参与积分 '{score_text}' 必须为整数。导入终止。"
            ) from None
        try:
            tenure = int(tenure_text)
        except ValueError:
            raise EmployeeImportError(
                f"第{line_no}行格式错误：工龄 '{tenure_text}' 必须为整数（月）。导入终止。"
            ) from None
        if tenure < 0:
            raise EmployeeImportError(f"第{line_no}行格式错误：工龄不能为负数。导入终止。")

        return {
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        }

    # -------------------------------------------------------------- statistics
    def department_counts(self):
        counts = {}
        for emp in self._employees:
            dept = department_of(emp["employee_id"])
            counts[dept] = counts.get(dept, 0) + 1
        return dict(sorted(counts.items()))

    def statistics_lines(self):
        if not self._employees:
            return ["No employee data loaded."]
        total = len(self._employees)
        scores = [e["score"] for e in self._employees]
        lines = [
            "==== Employee Statistics ====",
            f"Total employees: {total}",
            "Department headcount ratio:",
        ]
        for dept, count in self.department_counts().items():
            lines.append(f"  Dept {dept}: {count} ({count / total * 100:.2f}%)")
        lines.append(
            f"Participation points - max: {max(scores)}, min: {min(scores)}, "
            f"average: {sum(scores) / total:.2f}"
        )
        return lines

    def print_statistics(self):
        print("\n".join(self.statistics_lines()))

    # ----------------------------------------------------------- preview/query
    def preview(self, ascending=False, limit=10):
        """Top `limit` records sorted by tenure."""
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=not ascending)
        return ordered[:limit]

    def print_preview(self, ascending=False):
        if not self._employees:
            print("No employee data loaded.")
            return
        order = "ascending" if ascending else "descending"
        print(f"==== Preview: top 10 by tenure ({order}) ====")
        print_employee_table(self.preview(ascending=ascending))

    def query(self, employee_id):
        """Return the employee with the exact ID, or None."""
        for emp in self._employees:
            if emp["employee_id"] == str(employee_id).strip():
                return emp
        return None


def print_employee_table(employees):
    header = f"{'No.':<5}{'Name':<12}{'ID':<12}{'Dept':<6}{'Points':>8}{'Tenure(m)':>11}"
    print(header)
    for idx, emp in enumerate(employees, 1):
        print(
            f"{idx:<5}{emp['name']:<12}{emp['employee_id']:<12}"
            f"{department_of(emp['employee_id']):<6}{emp['score']:>8}{emp['tenure']:>11}"
        )
