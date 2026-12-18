"""User account services: registration, lookup, update, role change and deletion."""
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        student_id = _clean(student_id) or ""
        name = _clean(name) or ""
        tel = _clean(tel)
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
            return False, DB_ERROR_MSG
        log_operation("REGISTER", student_id, "new regular user registered")
        return True, f"Registration successful! Welcome, {name}. You can now log in with student ID {student_id}."

    def get_user_by_id(self, student_id):
        cleaned = _clean(student_id)
        if cleaned is None:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (cleaned,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime FROM user ORDER BY StudentId"
        )

    def update_user(self, student_id, name=None, password=None, tel=None):
        student_id = _clean(student_id) or ""
        try:
            if self.get_user_by_id(student_id) is None:
                return False, "User not found."
        except DatabaseError:
            return False, DB_ERROR_MSG
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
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
            params.append(_clean(tel))
        if not assignments:
            return False, "No changes were provided."
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                tuple(params),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("UPDATE_USER", student_id, "fields updated: " + ", ".join(a.split(" ")[0] for a in assignments))
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        student_id = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                if not is_admin and (row["IsAdmin"] or 0) == 1:
                    count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if count <= 1:
                        raise BusinessRuleError("At least one administrator must remain in the system.")
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("SET_ROLE", student_id, f"administrator={bool(is_admin)}")
        if is_admin:
            return True, f"{student_id} is now an administrator."
        return True, f"{student_id} is now a regular user."

    def delete_user(self, student_id):
        student_id = _clean(student_id) or ""
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)).fetchone()
                if row is None:
                    raise BusinessRuleError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                ).fetchone()["c"]
                if active:
                    raise BusinessRuleError(
                        f"This user still has {active} unreturned book(s). Returns must be completed first."
                    )
                if (row["IsAdmin"] or 0) == 1:
                    count = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if count <= 1:
                        raise BusinessRuleError("The last administrator account cannot be deleted.")
                # Release reservation queue positions held by this user
                while True:
                    reservation = conn.execute(
                        "SELECT Id, BookId, BookingState FROM user_book "
                        "WHERE StudentId = ? AND BookingState > 0 ORDER BY Id LIMIT 1",
                        (student_id,),
                    ).fetchone()
                    if reservation is None:
                        break
                    conn.execute("DELETE FROM user_book WHERE Id = ?", (reservation["Id"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 WHERE BookId = ? AND BookingState > ?",
                        (reservation["BookId"], reservation["BookingState"]),
                    )
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                        (reservation["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("DELETE_USER", student_id, "user account deleted")
        return True, f"User {student_id} has been deleted."


user_service = UserService()
