"""Employee list management: import, statistics, preview and query."""

from utils.file_utils import FileUtils


HEADER_KEYWORDS = {"points", "score", "participation points", "积分", "参与积分"}
MIN_ID_LENGTH = 2


class ImportFormatError(ValueError):
    """Raised when the employee file is missing fields or has an invalid format."""


def dept_of(employee_id):
    """Department code is the first 2 digits of the employee ID."""
    return employee_id[:2]


def _split_fields(line):
    """Split a record line by tab, comma (ASCII or full-width) or whitespace."""
    line = line.replace("，", ",")
    if "\t" in line:
        parts = line.split("\t")
    elif "," in line:
        parts = line.split(",")
    else:
        parts = line.split()
    return [p.strip() for p in parts]


def parse_lines(lines):
    """Parse raw lines into employee records. Raises ImportFormatError on any problem."""
    records = []
    seen_ids = set()
    first_record_line = True

    for lineno, raw in enumerate(lines, start=1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue

        fields = _split_fields(line)

        if first_record_line:
            first_record_line = False
            if len(fields) >= 3 and fields[2].lower() in HEADER_KEYWORDS:
                continue

        if len(fields) != 4:
            raise ImportFormatError(
                f"导入失败：第{lineno}行格式错误，应包含4个字段"
                f"（姓名、工号、参与积分、司龄月数），实际检测到{len(fields)}个字段。导入已终止。"
            )

        name, employee_id, score_text, tenure_text = fields

        if not name or not employee_id or not score_text or not tenure_text:
            raise ImportFormatError(
                f"导入失败：第{lineno}行存在缺失字段（空值）。导入已终止。"
            )

        if len(employee_id) < MIN_ID_LENGTH:
            raise ImportFormatError(
                f"导入失败：第{lineno}行工号'{employee_id}'格式错误，长度至少为{MIN_ID_LENGTH}位。导入已终止。"
            )

        try:
            score = int(score_text)
        except ValueError:
            raise ImportFormatError(
                f"导入失败：第{lineno}行参与积分必须为整数，实际为'{score_text}'。导入已终止。"
            )
        if score < 0:
            raise ImportFormatError(
                f"导入失败：第{lineno}行参与积分不能为负数。导入已终止。"
            )

        try:
            tenure = int(tenure_text)
        except ValueError:
            raise ImportFormatError(
                f"导入失败：第{lineno}行司龄必须为整数月数，实际为'{tenure_text}'。导入已终止。"
            )
        if tenure < 0:
            raise ImportFormatError(
                f"导入失败：第{lineno}行司龄不能为负数。导入已终止。"
            )

        if employee_id in seen_ids:
            raise ImportFormatError(
                f"导入失败：第{lineno}行工号'{employee_id}'重复。导入已终止。"
            )
        seen_ids.add(employee_id)

        records.append({
            "name": name,
            "employee_id": employee_id,
            "score": score,
            "tenure": tenure,
        })

    if not records:
        raise ImportFormatError("导入失败：文件中没有有效的员工记录。导入已终止。")
    return records


class EmployeeManager:
    """Manages the imported employee list."""

    def __init__(self):
        self._employees = []

    @property
    def employees(self):
        """Return a copy of the employee list."""
        return list(self._employees)

    def has_data(self):
        return bool(self._employees)

    def load_from_file(self, path):
        """
        Import employees from a CSV/text file.
        On failure an ImportFormatError (with a Chinese message) is raised and
        the previously loaded data is left untouched.
        Returns the number of imported records.
        """
        lines = FileUtils().read_lines(path)
        records = parse_lines(lines)
        self._employees = records
        return len(records)

    def get_statistics(self):
        """Return summary statistics of the employee list."""
        emps = self._employees
        total = len(emps)
        if total == 0:
            return {
                "total": 0,
                "departments": {},
                "score_max": 0,
                "score_min": 0,
                "score_avg": 0.0,
            }
        dept_counts = {}
        for e in emps:
            dept = dept_of(e["employee_id"])
            dept_counts[dept] = dept_counts.get(dept, 0) + 1
        departments = {
            d: (c, c / total) for d, c in sorted(dept_counts.items())
        }
        scores = [e["score"] for e in emps]
        return {
            "total": total,
            "departments": departments,
            "score_max": max(scores),
            "score_min": min(scores),
            "score_avg": sum(scores) / total,
        }

    def top_by_tenure(self, descending=False, limit=10):
        """Return up to `limit` records sorted by length of employment."""
        return sorted(
            self._employees, key=lambda e: e["tenure"], reverse=descending
        )[:limit]

    def find_by_id(self, employee_id):
        """Return the record with the exact employee ID, or None."""
        target = (employee_id or "").strip()
        for e in self._employees:
            if e["employee_id"] == target:
                return e
        return None
