"""User account service: registration, lookup, update, deletion and privilege management."""
from services.auth_service import auth_service
from services.common import actor_id, opt_text
from utils.database import db_manager, friendly_db_error
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    """Business operations on user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        for ok, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, message
        sid = str(student_id).strip()
        try:
            with db_manager.transaction():
                if db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID {sid} is already registered."
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, str(name).strip(), encryptor.md5_hash(password), opt_text(tel)),
                )
        except Exception as exc:
            return False, friendly_db_error("register_user", exc)
        log_operation("REGISTER", sid, "new user registered")
        return True, f"Registration successful! Student ID {sid} is now registered."

    def get_user_by_id(self, student_id):
        """Return the user record (without password) or None."""
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all user records (without passwords)."""
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    def count_admins(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the provided fields of a user. None means unchanged. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        fields = {}
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            fields["Name"] = str(name).strip()
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            fields["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            fields["tel"] = opt_text(tel)
        if not fields:
            return False, "No changes were specified."
        try:
            with db_manager.transaction():
                if not db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                assignments = ", ".join(f"{column} = ?" for column in fields)
                db_manager.execute_update(
                    f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    list(fields.values()) + [sid],
                )
        except Exception as exc:
            return False, friendly_db_error("update_user", exc)
        log_operation("UPDATE_USER", actor_id(), f"user {sid} updated fields={','.join(fields)}")
        return True, f"User {sid} updated successfully."

    def set_privilege(self, student_id, is_admin):
        """Set the privilege level of a user. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        new_value = 1 if is_admin else 0
        try:
            with db_manager.transaction():
                rows = db_manager.execute_query("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                if int(rows[0]["IsAdmin"] or 0) == new_value:
                    return True, "The user already has this privilege level."
                if new_value == 0 and self.count_admins() <= 1:
                    return False, "Cannot remove administrator rights from the last administrator."
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (new_value, sid),
                )
        except Exception as exc:
            return False, friendly_db_error("set_privilege", exc)
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            current["IsAdmin"] = new_value
        level = "administrator" if new_value else "regular user"
        log_operation("SET_PRIVILEGE", actor_id(), f"user {sid} set to {level}")
        return True, f"User {sid} is now a {level}."

    def delete_user(self, student_id):
        """Delete a user and their circulation history. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction():
                rows = db_manager.execute_query("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                active = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["c"]
                if active:
                    return False, "Cannot delete: the user has active loans or reservations. Return books and cancel reservations first."
                if int(rows[0]["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
                    return False, "Cannot delete the last administrator."
                db_manager.execute_update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except Exception as exc:
            return False, friendly_db_error("delete_user", exc)
        log_operation("DELETE_USER", actor_id(), f"user {sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
