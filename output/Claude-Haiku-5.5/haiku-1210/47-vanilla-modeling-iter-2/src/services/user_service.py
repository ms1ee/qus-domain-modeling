"""User account management: registration, login verification, CRUD and permissions."""
from models.entities import User
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    def verify_login(self, student_id, password):
        """Return the User if credentials are correct, otherwise None."""
        if not student_id or not password:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        except DatabaseError:
            return None
        if not rows:
            return None
        if rows[0]["Password"] != encryptor.md5_hash(password):
            return None
        return User.from_row(rows[0])

    def register_user(self, student_id, name, password, tel=None):
        ok, err = validator.validate_student_id(student_id)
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

        sid = str(student_id).strip()
        nm = str(name).strip()
        tel_value = validator._text(tel) or None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("register", sid, "new user account registered")
        return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (validator._text(student_id),))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(r) for r in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = validator._text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        changes = {}
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            changes["Name"] = str(name).strip()
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            changes["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            changes["tel"] = validator._text(tel) or None
        if not changes:
            return False, "No changes were provided."
        set_clause = ", ".join(f"{col} = ?" for col in changes)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                list(changes.values()) + [sid],
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", sid, f"fields updated: {', '.join(changes.keys())}")
        return True, "User information updated successfully."

    def set_permission(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = validator._text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user.admin == bool(is_admin):
            return True, "The user already has this permission level."
        try:
            if not is_admin:
                admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                if admins <= 1:
                    return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("set_permission", sid, f"permission changed to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        from services.auth_service import auth_service  # local import avoids circular import

        sid = validator._text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if auth_service.current_user is not None and auth_service.current_user.student_id == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ).fetchone()["c"]
                if active > 0:
                    raise BusinessError("This user has active loans or reservations and cannot be deleted.")
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete_user", sid, "user account deleted")
        return True, f"User {sid} deleted successfully."


user_service = UserService()
