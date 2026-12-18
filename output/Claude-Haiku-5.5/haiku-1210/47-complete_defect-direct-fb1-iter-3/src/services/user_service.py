"""User account management: registration, lookup, update, permission and deletion."""
from services.circulation_utils import renumber_queue
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessError
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    def fetch_user(self, student_id, include_password=False):
        columns = "*" if include_password else USER_COLUMNS
        rows = db_manager.execute_query(
            f"SELECT {columns} FROM user WHERE StudentId = ?", (_clean(student_id),)
        )
        return rows[0] if rows else None

    def get_user_by_id(self, student_id):
        """Return the stored user record (Password holds the 32-character MD5 hash), or None."""
        try:
            return self.fetch_user(student_id, include_password=True)
        except DatabaseError:
            return None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_tel(tel)
        if not ok:
            return False, err
        clean_name = _clean(name)
        clean_tel = _clean(tel) or None
        try:
            if self.fetch_user(sid) is not None:
                return False, f"Registration failed: student ID '{sid}' already exists."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), clean_tel),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("USER_REGISTER", sid, "New user registered")
        return True, f"Registration successful. Welcome, {clean_name}! Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        try:
            if self.fetch_user(sid) is None:
                return False, "User not found."
        except DatabaseError:
            return False, "Update failed due to a database error."

        assignments, params, changed = [], [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(_clean(name))
            changed.append("name")
        if password is not None and str(password) != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            clean_tel = _clean(tel)
            if clean_tel == "":
                assignments.append("tel = NULL")
            else:
                ok, err = validator.validate_tel(clean_tel)
                if not ok:
                    return False, err
                assignments.append("tel = ?")
                params.append(clean_tel)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("USER_UPDATE", sid, "Updated: " + ", ".join(changed))
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin):
        sid = _clean(student_id)
        try:
            user = self.fetch_user(sid)
            if user is None:
                return False, "User not found."
            currently_admin = int(user.get("IsAdmin") or 0) == 1
            target_admin = bool(is_admin)
            if currently_admin == target_admin:
                role = "administrator" if target_admin else "regular user"
                return True, f"'{sid}' is already a {role}."
            if currently_admin and not target_admin:
                admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                if admins <= 1:
                    return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if target_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Permission change failed due to a database error."
        role = "administrator" if target_admin else "regular user"
        log_operation("USER_PERMISSION", sid, f"Role changed to {role}")
        return True, f"Permission for '{sid}' changed to {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    raise BusinessError("User not found.")
                if user["IsAdmin"] == 1:
                    admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        raise BusinessError("The last administrator cannot be deleted.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active:
                    raise BusinessError(
                        f"This user still has {active} borrowed book(s). The books must be returned first."
                    )
                affected_books = [
                    row["BookId"] for row in conn.execute(
                        "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ?", (sid,)
                    ).fetchall()
                ]
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for book_id in affected_books:
                    renumber_queue(conn, book_id)
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("USER_DELETE", sid, "User and related circulation records deleted")
        return True, f"User '{sid}' and related circulation records have been deleted."


user_service = UserService()
