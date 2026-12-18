"""User account management."""
import sqlite3

from models.user import User
from services.auth_service import auth_service
from utils.database import BusinessError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

DB_ERROR_MESSAGE = "A database error occurred. Please try again later."


class UserService:
    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        sid = str(student_id or "").strip()
        uname = str(name or "").strip()
        contact = str(tel or "").strip() or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_contact(contact),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, uname, encryptor.md5_hash(password), 1 if is_admin else 0, contact),
            )
        except sqlite3.IntegrityError:
            return False, "This student ID is already registered."
        except sqlite3.Error as exc:
            log_error("create_user", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("CREATE_USER", auth_service.current_student_id(), f"user={sid} role={role}")
        return True, f"User {sid} ({role}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = self.create_user(student_id, name, password, tel, is_admin=0)
        if ok:
            return True, f"Registration successful! Please log in with student ID {student_id.strip()}."
        return False, msg

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates = {}
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            updates["Name"] = str(name).strip()
        if tel is not None:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            updates["tel"] = str(tel).strip() or None
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates["Password"] = encryptor.md5_hash(password)
        if not updates:
            return False, "No changes were provided."
        set_clause = ", ".join(f"{column} = ?" for column in updates)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                [*updates.values(), sid],
            )
        except sqlite3.Error as exc:
            log_error("update_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_USER", auth_service.current_student_id(),
                      f"user={sid} fields={','.join(updates)}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_admin_user:
            admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
            if admins <= 1:
                return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except sqlite3.Error as exc:
            log_error("set_user_role", str(exc))
            return False, DB_ERROR_MESSAGE
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", auth_service.current_student_id(), f"user={sid} role={role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = str(student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise BusinessError("User not found.")
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active:
                    raise BusinessError(f"User {sid} still has {active} borrowed book(s). "
                                        "Return them before deleting the account.")
                reservations = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                ).fetchall()
                for res in reservations:
                    conn.execute("UPDATE user_book SET BookingState = BookingState - 1 "
                                 "WHERE BookId = ? AND BookingState > ?",
                                 (res["BookId"], res["BookingState"]))
                    conn.execute("UPDATE book SET NumBookinged = NumBookinged - 1 WHERE BookId = ?",
                                 (res["BookId"],))
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_USER", auth_service.current_student_id(), f"user={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
