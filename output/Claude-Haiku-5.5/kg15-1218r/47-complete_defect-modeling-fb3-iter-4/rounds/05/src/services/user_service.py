"""User account management service (CRUD, registration, roles)."""

from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


def _current_operator():
    from services.auth_service import auth_service
    user = auth_service.current_user
    return user.student_id if user is not None else None


class UserService:
    """Manages user accounts. Permission checks are performed by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular (non-administrator) user."""
        return self.create_user(student_id, name, password, tel=tel, is_admin=0)

    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return False, msg
        if is_admin not in (0, 1):
            return False, "Administrator flag must be 0 or 1."

        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = None if tel is None or not str(tel).strip() else str(tel).strip()
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, clean_name, encryptor.md5_hash(password), int(is_admin), clean_tel),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("user_create", _current_operator(), f"created user {sid} (admin={is_admin})")
        return True, f"User '{clean_name}' registered successfully with student ID {sid}."

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
            )
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError as exc:
            log_error("user_list", str(exc))
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
        return int(rows[0]["cnt"])

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means 'leave unchanged'."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments = []
        params = []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            text = str(tel).strip()
            assignments.append("tel = ?")
            params.append(text if text else None)
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError as exc:
            return False, str(exc)
        updated = self.get_user_by_id(user.student_id)
        if updated is None:
            return False, "Update could not be verified."
        log_operation("user_update", _current_operator(), f"updated user {user.student_id}")
        return True, "User information updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Change a user's privilege level (1 = administrator, 0 = regular user)."""
        if is_admin not in (0, 1):
            return False, "Privilege level must be 0 or 1."
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (int(is_admin), user.student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        label = "Administrator" if is_admin == 1 else "Regular user"
        log_operation("user_role", _current_operator(), f"user {user.student_id} set to {label}")
        return True, f"Privilege level of user {user.student_id} changed to {label}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (user.student_id,),
                ).fetchone()["cnt"]
                if active:
                    return False, "This user still has active loans or reservations. Resolve them first."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("user_delete", _current_operator(), f"deleted user {user.student_id}")
        return True, f"User '{user.name}' ({user.student_id}) deleted."


user_service = UserService()
