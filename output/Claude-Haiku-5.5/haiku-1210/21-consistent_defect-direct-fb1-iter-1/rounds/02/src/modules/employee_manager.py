"""Employee list management: import, statistics, preview and query."""

from collections import Counter

from utils.file_utils import FileUtils
from utils.stats_utils import department_of, mean


class EmployeeManager:
    PREVIEW_SIZE = 10

    def __init__(self, file_utils=None):
        self._file_utils = file_utils or FileUtils()
        self._employees = []

    def get_employees(self):
        """Return a shallow copy of the loaded employee records."""
        return [dict(e) for e in self._employees]

    def import_file(self, path):
        """Import an employee file. Returns True on success, False otherwise."""
        try:
            employees = self._file_utils.read_employee_file(path)
        except (ValueError, OSError) as exc:
            print(f"导入失败：{exc}")
            return False
        self._employees = employees
        print(f"导入成功，共导入 {len(employees)} 条员工记录。")
        return True

    def show_statistics(self):
        if not self._employees:
            print("No employee data loaded.")
            return
        total = len(self._employees)
        print("\n=== Employee Statistics ===")
        print(f"Total number of people: {total}")

        counts = Counter(department_of(e["employee_id"]) for e in self._employees)
        print("Department headcount ratios (department = first 2 digits of employee ID):")
        for dept in sorted(counts):
            count = counts[dept]
            print(f"  Department {dept}: {count} ({count / total * 100:.2f}%)")

        scores = [e["score"] for e in self._employees]
        print(
            "Participation points - maximum: {}, minimum: {}, average: {:.2f}".format(
                max(scores), min(scores), mean(scores)
            )
        )

    def preview(self, order="desc"):
        """Print the top 10 records sorted by length of employment."""
        if not self._employees:
            print("No employee data loaded.")
            return
        reverse = order == "desc"
        ordered = sorted(self._employees, key=lambda e: e["tenure"], reverse=reverse)
        label = "descending" if reverse else "ascending"
        print(f"\n=== Top {self.PREVIEW_SIZE} by length of employment ({label}) ===")
        self._print_table(ordered[: self.PREVIEW_SIZE])

    def query_by_id(self, employee_id):
        """Find an employee by exact employee ID. Returns the record or None."""
        employee_id = str(employee_id).strip()
        for employee in self._employees:
            if employee["employee_id"] == employee_id:
                print("\n=== Employee Found ===")
                print(f"Name: {employee['name']}")
                print(f"Employee ID: {employee['employee_id']}")
                print(f"Department: {department_of(employee['employee_id'])}")
                print(f"Participation points: {employee['score']}")
                print(f"Length of employment (months): {employee['tenure']}")
                return dict(employee)
        print(f"No employee found with ID '{employee_id}'.")
        return None

    @staticmethod
    def _print_table(records):
        print("{:<5} {:<20} {:<12} {:<6} {:<8} {}".format(
            "No.", "Name", "Employee ID", "Dept", "Points", "Tenure"))
        for i, e in enumerate(records, 1):
            print("{:<5} {:<20} {:<12} {:<6} {:<8} {}".format(
                i, e["name"], e["employee_id"], department_of(e["employee_id"]),
                e["score"], e["tenure"]))
