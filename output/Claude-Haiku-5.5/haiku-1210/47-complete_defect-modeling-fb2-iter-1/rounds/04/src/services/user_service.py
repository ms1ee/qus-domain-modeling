"""User account management: registration, lookup, profile, roles and deletion."""
from models.entities import User
from utils.database import BusinessRuleError, DatabaseError, db_manager, reindex_reservation_queue
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_optional, clean_text, validator


class UserService:
    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        name_text = clean_text(name)
        tel_value = clean_optional(tel)
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_tel(tel_value),
        ):
            if not ok:
                return False, message
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("REGISTER", sid, f"name={name_text}")
        return True, f"Registration successful! Welcome, {name_text}. Your student ID is {sid}."

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        ok, message = self.register_user(student_id, name, password, tel)
        if ok and is_admin:
            role_ok, role_message = self.set_admin_role(student_id, True)
            message = f"{message} {role_message}" if role_ok else f"{message} Role change failed: {role_message}"
        return ok, message

    def update_user_info(self, student_id, name=None, tel=None, password=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_name, new_tel, new_hash = user.name, user.tel, user.password_hash
        if name is not None and clean_text(name) != "":
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            new_name = clean_text(name)
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            new_tel = clean_optional(tel)
        if password is not None and password != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            new_hash = encryptor.md5_hash(password)
        try:
            db_manager.execute_update(
                "UPDATE user SET Name = ?, tel = ?, Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_name, new_tel, new_hash, user.student_id),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", user.student_id, "profile updated")
        return True, "User information updated successfully."

    def set_admin_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            if not is_admin and user.is_admin:
                admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                if admins <= 1:
                    return False, "Cannot remove the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, user.student_id),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        log_operation("SET_ROLE", user.student_id, f"is_admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User {user.student_id} is now {role}."

    def delete_user(self, student_id):
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active:
                    raise BusinessRuleError(
                        f"User {sid} still has {active} borrowed book(s). Ask them to return the books first."
                    )
                reserved = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                ).fetchall()
                affected = set()
                for row in reserved:
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (row["BookId"],),
                    )
                    affected.add(row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
                for book_id in affected:
                    reindex_reservation_queue(conn, book_id)
        except BusinessRuleError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            log_error("DELETE_USER", str(exc))
            return False, "Could not delete the user because of a database error."
        log_operation("DELETE_USER", sid, "user and related records removed")
        return True, f"User {sid} and related records were deleted."


user_service = UserService()
