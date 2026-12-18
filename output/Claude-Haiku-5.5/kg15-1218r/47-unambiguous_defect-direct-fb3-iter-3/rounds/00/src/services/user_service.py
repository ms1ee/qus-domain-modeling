"""User account management: registration, queries, updates, roles and deletion."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _text(value):
    return "" if value is None else str(value).strip()


def _sanitize(row):
    """Convert a row to a dict without the password hash."""
    if row is None:
        return None
    data = dict(row)
    data.pop("Password", None)
    data["IsAdmin"] = int(data.get("IsAdmin") or 0)
    return data


class UserService:
    """Provides CRUD operations on user accounts. Password hashes are never returned."""

    def register_user(self, student_id, name, password, tel=None):
        student_id = _text(student_id)
        name = _text(name)
        password = "" if password is None else str(password)
        tel = _text(tel) or None

        checks = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        )
        for ok, message in checks:
            if not ok:
                return False, message

        try:
            if self.get_user_by_id(student_id) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER", student_id, f"New user registered: {name}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return _sanitize(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [_sanitize(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_text(name))
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_text(tel) or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                tuple(params + [sid]),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, "User information updated")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = _text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user["IsAdmin"] == target:
            return True, "No change: the user already has that role."
        try:
            if target == 0:
                admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                if admins <= 1:
                    return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        role = "administrator" if target == 1 else "regular user"
        log_operation("SET_ROLE", sid, f"Role changed to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = _text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["cnt"]
                if active:
                    return False, f"User has {active} active loan(s) or reservation(s). Resolve them first."
                if int(row["IsAdmin"] or 0) == 1:
                    admins = conn.execute("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1").fetchone()["cnt"]
                    if admins <= 1:
                        return False, "Cannot delete the last administrator."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("DELETE_USER", sid, "User deleted")
        return True, f"User {sid} deleted successfully."


user_service = UserService()
