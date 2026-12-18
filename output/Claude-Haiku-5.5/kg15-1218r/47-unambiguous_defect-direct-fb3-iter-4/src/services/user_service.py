"""User account management: registration, queries, updates, deletion and privileges."""

from services.auth_service import auth_service
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _optional(value):
    """Return a stripped string, or None when the value is empty."""
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """Business logic for user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = str(student_id or "").strip()
        if not sid:
            return None
        rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        return int(db_manager.scalar("SELECT COUNT(*) AS value FROM user"))

    def count_admins(self):
        return int(db_manager.scalar("SELECT COUNT(*) AS value FROM user WHERE IsAdmin = 1"))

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
        clean_name = str(name).strip()
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        rows = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, clean_name, encryptor.md5_hash(str(password)), _optional(tel)),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("REGISTER", sid, "regular user account created")
        return True, f"Registration successful! Account {sid} ({clean_name}) has been saved."

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means unchanged. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(str(name).strip())
            changed.append("name")
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(_optional(tel))
            changed.append("contact")
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(str(password)))
            changed.append("password")
        if not assignments:
            return False, "No changes were specified."
        params.append(sid)
        rows = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            params,
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        log_operation("UPDATE_USER", auth_service.actor_id(), f"user={sid} changed={','.join(changed)}")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id):
        """Delete a user with no active loans or reservations. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as conn:
                active = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book "
                    "WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if int(active[0]["cnt"]) > 0:
                    return False, "This user still has active loans or reservations. Resolve them first."
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, DB_ERROR_MESSAGE
        log_operation("DELETE_USER", auth_service.actor_id(), f"user={sid} deleted")
        return True, f"User {sid} has been deleted."

    def set_admin(self, student_id, is_admin):
        """Set the privilege level of a user. Returns (bool, str)."""
        sid = str(student_id or "").strip()
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        currently_admin = int(user["IsAdmin"] or 0) == 1
        target_admin = bool(is_admin)
        if currently_admin == target_admin:
            return True, "No change: the user already has this privilege level."
        if currently_admin and not target_admin and self.count_admins() <= 1:
            return False, "Cannot demote the last administrator account."
        rows = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if target_admin else 0, sid),
        )
        if rows != 1:
            return False, DB_ERROR_MESSAGE
        role = "an administrator" if target_admin else "a regular user"
        log_operation("SET_PRIVILEGE", auth_service.actor_id(), f"user={sid} role={role}")
        return True, f"{sid} is now {role}."


user_service = UserService()
