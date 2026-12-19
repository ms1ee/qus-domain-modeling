"""Small shared helper functions."""


def get_department(employee_id):
    """Return the department code, parsed from the first 2 digits of the employee ID."""
    return str(employee_id).strip()[:2]
