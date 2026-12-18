"""User account management: registration, lookup, update, roles and deletion."""
from utils.database import BusinessRuleError, DatabaseError, db_manager, fetch_dicts
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    @staticmethod
    def _check_fields(student_id, name, password, tel):
        results = (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        )
        for ok, error in results:
            if not ok:
                return error
        return None

    @staticmethod
    def _count_admins(conn):
        rows = fetch_dicts(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(rows[0]["cnt"]) if rows else 0

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        sid = _clean(student_id)
        name = _clean(name)
        tel_value = _clean(tel) or None
        error = self._check_fields(sid, name, password, tel_value)
        if error:
            return False, error
        try:
            with db_manager.transaction() as conn:
                if fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError(f"Student ID {sid} is already registered.")
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (sid, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel_value),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("create_user", str(exc))
            return False, "Database error: the user could not be saved. Please try again."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_CREATE", sid, f"created {role} '{name}'")
        return True, f"User {sid} ({name}) was created successfully as {role}."

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.create_user(student_id, name, password, tel, is_admin=False)
        if ok:
            return True, f"Registration successful! Your student ID is {_clean(student_id)}. You can now log in."
        return False, message

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),)
            )
        except DatabaseError as exc:
            log_error("get_user_by_id", str(exc))
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError as exc:
            log_error("get_all_users", str(exc))
            return []

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
            return int(rows[0]["cnt"]) if rows else 0
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update fields that are not None. An empty tel string clears the contact."""
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError("User not found.")
                changes = []
                if name is not None:
                    name_value = _clean(name)
                    ok, error = validator.validate_name(name_value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes.append(("Name = ?", name_value))
                if password is not None and password != "":
                    ok, error = validator.validate_password(password)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes.append(("Password = ?", encryptor.md5_hash(password)))
                if tel is not None:
                    tel_value = _clean(tel)
                    ok, error = validator.validate_contact(tel_value)
                    if not ok:
                        raise BusinessRuleError(error)
                    changes.append(("tel = ?", tel_value or None))
                if not changes:
                    raise BusinessRuleError("No changes were provided.")
                set_sql = ", ".join(clause for clause, _ in changes)
                params = [value for _, value in changes] + [sid]
                conn.execute(f"UPDATE user SET {set_sql} WHERE StudentId = ?", params)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("update_user", str(exc))
            return False, "Database error: the user could not be updated."
        log_operation("USER_UPDATE", sid, "user information updated")
        return True, f"User {sid} was updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                currently_admin = int(rows[0]["IsAdmin"] or 0) == 1
                if currently_admin and not is_admin and self._count_admins(conn) <= 1:
                    raise BusinessRuleError("Cannot remove administrator rights from the last administrator.")
                conn.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                             (1 if is_admin else 0, sid))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("set_user_role", str(exc))
            return False, "Database error: the permission could not be changed."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", sid, f"role set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = fetch_dicts(conn, "SELECT * FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                active = fetch_dicts(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if active and int(active[0]["cnt"]) > 0:
                    raise BusinessRuleError(
                        "Cannot delete: the user still has active loans or reservations."
                    )
                if int(rows[0]["IsAdmin"] or 0) == 1 and self._count_admins(conn) <= 1:
                    raise BusinessRuleError("Cannot delete the last administrator account.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("delete_user", str(exc))
            return False, "Database error: the user could not be deleted."
        log_operation("USER_DELETE", sid, "user and history records deleted")
        return True, f"User {sid} was deleted."


user_service = UserService()
