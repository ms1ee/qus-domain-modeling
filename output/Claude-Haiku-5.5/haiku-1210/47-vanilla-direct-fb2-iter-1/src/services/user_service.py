"""User account management: registration, lookup, update, permissions and deletion."""
from services.common import clean, current_operator, db_guard
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Manages the user table. Passwords are stored as MD5 hashes."""

    _PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"

    @db_guard
    def register_user(self, student_id, name, password, tel=None):
        sid = clean(student_id)
        name_c = clean(name)
        tel_c = clean(tel) or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_c),
            validator.validate_password(password),
            validator.validate_tel(tel_c),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name_c, encryptor.md5_hash(password), tel_c),
        )
        log_operation("USER_REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {name_c}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {self._PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_user_credentials(self, student_id):
        """Internal: returns the full row including the password hash (for login only)."""
        sid = clean(student_id)
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            f"SELECT {self._PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    def count_admins(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]

    @db_guard
    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name_c = clean(name)
            ok, msg = validator.validate_name(name_c)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name_c)
        if tel is not None:
            tel_c = clean(tel)
            ok, msg = validator.validate_tel(tel_c)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel_c or None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        changed = [item.split(" =")[0] for item in assignments]
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        log_operation("USER_UPDATE", current_operator(), f"updated user {sid}: {', '.join(changed)}")
        return True, f"User {sid} updated successfully."

    @db_guard
    def set_admin_flag(self, student_id, is_admin):
        sid = clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and user["IsAdmin"] and self.count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        role = "an administrator" if is_admin else "a regular user"
        log_operation("PERMISSION_CHANGE", current_operator(), f"user {sid} is now {role}")
        return True, f"User {sid} is now {role}."

    @db_guard
    def delete_user(self, student_id):
        sid = clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        result = (False, "Deletion failed.")
        with db_manager.transaction() as conn:
            active = db_manager.fetch_with(
                conn,
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )[0]["c"]
            if active > 0:
                result = (False, "This user still has borrowed books or active reservations. Return them first.")
            elif user["IsAdmin"] and self.count_admins() <= 1:
                result = (False, "At least one administrator must remain in the system.")
            else:
                db_manager.execute_with(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.execute_with(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
                result = (True, f"User {sid} has been deleted.")
        if result[0]:
            log_operation("USER_DELETE", current_operator(), f"deleted user {sid}")
        return result


user_service = UserService()
