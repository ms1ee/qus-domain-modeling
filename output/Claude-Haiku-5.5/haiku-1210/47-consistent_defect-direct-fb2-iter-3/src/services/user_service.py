"""User account management service."""
from utils.database import DB_ERRORS, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def public_user(row):
    """Return a copy of a user record without the password hash."""
    if row is None:
        return None
    return {key: value for key, value in row.items() if key != "Password"}


class UserService:
    """CRUD operations on user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return public_user(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [public_user(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
        return rows[0]["total"] if rows else 0

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        return rows[0]["total"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        sid = _text(student_id)
        uname = _text(name)
        tel_text = _text(tel) or None

        ok, error = validator.validate_student_id(sid)
        if not ok:
            return False, error
        ok, error = validator.validate_name(uname)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        if tel_text is not None:
            ok, error = validator.validate_tel(tel_text)
            if not ok:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."

        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), tel_text),
            )
        except DB_ERRORS as exc:
            log_error("register_user", str(exc))
            return False, "Registration failed due to a database error."
        log_operation("register_user", sid, f"new user '{uname}' registered")
        return True, f"Registration successful! Student ID: {sid}, Name: {uname}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(_text(name))
        if password is not None:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            text = _text(tel)
            if text:
                ok, error = validator.validate_tel(text)
                if not ok:
                    return False, error
                params.append(text)
            else:
                params.append(None)
            assignments.append("tel = ?")
        if not assignments:
            return False, "No changes were provided."
        params.append(user["StudentId"])
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                params,
            )
        except DB_ERRORS as exc:
            log_error("update_user", str(exc))
            return False, "Update failed due to a database error."
        log_operation("update_user", user["StudentId"], "user information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user.get("IsAdmin") or 0) == target:
            return True, "The user already has this role."
        if target == 0 and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator account."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, user["StudentId"]),
            )
        except DB_ERRORS as exc:
            log_error("set_user_role", str(exc))
            return False, "Role change failed due to a database error."
        role = "administrator" if target else "regular user"
        log_operation("change_role", user["StudentId"], f"role changed to {role}")
        return True, f"User {user['StudentId']} is now a {role}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        active = db_manager.execute_query(
            "SELECT COUNT(*) AS total FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        )
        if not active:
            return False, "Could not verify the user's circulation records. Deletion cancelled."
        if active[0]["total"] > 0:
            return False, "This user still has active loans or reservations. Return books and cancel reservations first."
        if int(user.get("IsAdmin") or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as conn:
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DB_ERRORS as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", sid, "user account and history deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
