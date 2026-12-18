"""User account management: registration, CRUD, permissions."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from models.entities import User
from services.common import clean, current_actor_id
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    """Provides user account operations. Permission checks happen in the menus."""

    def add_user(self, student_id, name, password, tel=None, is_admin=0):
        sid = clean(student_id)
        name_v = clean(name)
        tel_v = clean(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(name_v),
            validator.validate_password(password),
            validator.validate_tel(tel_v),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name_v, encryptor.md5_hash(password), 1 if is_admin else 0, tel_v or None),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("add_user", current_actor_id(), f"student_id={sid} admin={bool(is_admin)}")
        return True, f"Account created for {name_v} (student ID: {sid})."

    def register_user(self, student_id, name, password, tel=None):
        ok, message = self.add_user(student_id, name, password, tel, 0)
        if ok:
            return True, f"Registration successful! Welcome, {clean(name)}. Your student ID is {clean(student_id)}."
        return False, message

    def get_user_by_id(self, student_id):
        sid = clean(student_id)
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

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
            return int(rows[0]["total"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if clean(name):
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(clean(name))
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_v = clean(tel)
            ok, error = validator.validate_tel(tel_v)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel_v or None)
        if not assignments:
            return False, "No changes were provided."
        params.append(sid)
        sql = f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?"
        try:
            db_manager.execute_update(sql, tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        fields = [item.split(" ")[0] for item in assignments]
        log_operation("update_user", current_actor_id(), f"student_id={sid} fields={fields}")
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        level = "administrator" if is_admin else "regular user"
        log_operation("change_permission", current_actor_id(), f"student_id={sid} level={level}")
        return True, f"Privilege level of {sid} changed to {level}."

    def delete_user(self, student_id):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                result = self._delete_in_tx(conn, sid)
        except DatabaseError as exc:
            return False, str(exc)
        return result

    def _delete_in_tx(self, conn, sid):
        active = conn.execute(
            "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
            (sid,),
        ).fetchone()[0]
        if active:
            return False, (
                f"Cannot delete: the user has {active} active loan(s) or reservation(s). "
                "Return or cancel them first."
            )
        conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
        conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("delete_user", current_actor_id(), f"student_id={sid}")
        return True, f"User {sid} and their history were deleted."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists."""
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
        except DatabaseError as exc:
            return False, str(exc)
        if int(rows[0]["total"]) > 0:
            return False, "Administrator account already exists."
        ok, message = self.add_user(DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD, None, 1)
        if ok:
            return True, (
                f"Default administrator created (ID: {DEFAULT_ADMIN_ID}). "
                "Please change its credentials after the first login."
            )
        return False, message


user_service = UserService()
