"""Employee list import, summary statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils


class EmployeeFormatError(Exception):
    """Raised when the imported employee file is malformed."""


def get_department(employee):
    """Department is the first 2 digits of the employee ID."""
    return str(employee["employee_id"])[:2]


class EmployeeManager:
    """Manages the imported employee list."""

    PREVIEW_SIZE = 10
    HEADER_NAMES = {"姓名", "name"}

    def __init__(self):
        self.employees = []

    def import_file(self, path):
        """Import an employee file. Returns True on success, False otherwise."""
        try:
            text = FileUtils().read_text_file(path)
        except (OSError, ValueError) as exc:
            print(f"错误：无法读取文件 {path}（{exc}）。导入已终止。")
            return False

        try:
            employees = self.parse_text(text)
        except EmployeeFormatError as exc:
            print(f"错误：{exc} 导入已终止。")
            return False

        if not employees:
            print("错误：文件中没有有效的员工记录。导入已终止。")
            return False

        self.employees = employees
        print(f"成功导入 {len(employees)} 条员工记录。")
        self.print_summary()
        return True

    @classmethod
    def parse_text(cls, text):
        """Parse CSV/text content into a list of employee dicts."""
        employees = []
        seen_ids = set()
        lines = [line.strip() for line in text.splitlines() if line.strip()]

        for lineno, raw in enumerate(lines, 1):
            line = raw.replace("，", ",")
            if "," in line:
                parts = line.split(",")
            elif "\t" in line:
                parts = line.split("\t")
            else:
                parts = line.split()
            parts = [part.strip() for part in parts]

            if lineno == 1 and parts and parts[0].lower() in cls.HEADER_NAMES:
                continue

            if len(parts) != 4:
                raise EmployeeFormatError(
                    f"第{lineno}行格式错误：需要包含姓名、工号、参与积分、在职月数四个字段，"
                    f"当前为{len(parts)}个字段。"
                )

            name, emp_id, score_text, tenure_text = parts
            if not name:
                raise EmployeeFormatError(f"第{lineno}行缺少姓名字段。")
            if not emp_id:
                raise EmployeeFormatError(f"第{lineno}行缺少工号字段。")
            if not score_text:
                raise EmployeeFormatError(f"第{lineno}行缺少参与积分字段。")
            if not tenure_text:
                raise EmployeeFormatError(f"第{lineno}行缺少在职月数字段。")

            try:
                score = int(score_text)
            except ValueError:
                raise EmployeeFormatError(
                    f"第{lineno}行参与积分必须为整数（当前值：{score_text}）。"
                ) from None
            try:
                tenure = int(tenure_text)
            except ValueError:
                raise EmployeeFormatError(
                    f"第{lineno}行在职月数必须为整数（当前值：{tenure_text}）。"
                ) from None

            if score < 0:
                raise EmployeeFormatError(f"第{lineno}行参与积分不能为负数。")
            if tenure < 0:
                raise EmployeeFormatError(f"第{lineno}行在职月数不能为负数。")
            if emp_id in seen_ids:
                raise EmployeeFormatError(f"第{lineno}行工号 {emp_id} 重复。")
            seen_ids.add(emp_id)

            employees.append({
                "name": name,
                "employee_id": emp_id,
                "score": score,
                "tenure": tenure,
            })
        return employees

    def print_summary(self):
        """Print total headcount, department ratios and points statistics."""
        employees = self.employees
        if not employees:
            print("暂无员工数据。")
            return

        total = len(employees)
        print("\n--- 名单统计 ---")
        print(f"总人数：{total}")

        print("部门人数占比：")
        counts = Counter(get_department(emp) for emp in employees)
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  部门 {dept}：{count} 人（{count / total * 100:.2f}%）")

        scores = [emp["score"] for emp in employees]
        avg = sum(scores) / total
        print(
            f"参与积分 - 最大值：{max(scores)}  最小值：{min(scores)}  平均值：{avg:.2f}"
        )

    def preview(self, descending=False):
        """Show top records sorted by length of employment."""
        if not self.employees:
            print("暂无员工数据。")
            return
        ordered = sorted(
            self.employees, key=lambda emp: emp["tenure"], reverse=descending
        )[: self.PREVIEW_SIZE]
        order_text = "降序" if descending else "升序"
        print(f"\n--- 按在职月数{order_text}预览（前{len(ordered)}条）---")
        self._print_table(ordered)

    def query(self, employee_id):
        """Precise query by employee ID. Returns the record or None."""
        for emp in self.employees:
            if emp["employee_id"] == employee_id:
                print("\n--- 查询结果 ---")
                self._print_table([emp])
                return emp
        return None

    @staticmethod
    def _print_table(rows):
        print(f"{'序号':<6}{'姓名':<12}{'工号':<12}{'部门':<6}{'积分':<8}{'在职月数':<8}")
        for index, emp in enumerate(rows, 1):
            print(
                f"{index:<6}{emp['name']:<12}{emp['employee_id']:<12}"
                f"{get_department(emp):<6}{emp['score']:<8}{emp['tenure']:<8}"
            )
