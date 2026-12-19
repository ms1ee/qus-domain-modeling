"""User account management: registration, query, update, delete and permissions."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager, fetch_dicts
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Provides CRUD and permission operations for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        uname = _clean(name)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
        ):
            if not ok:
                return False, msg
        tel_value = _clean(tel)
        if tel_value:
            ok, msg = validator.validate_tel(tel_value)
            if not ok:
                return False, msg
        try:
            with db_manager.transaction() as conn:
                if fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), tel_value or None),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "New user registered")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (_clean(student_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        try:
            with db_manager.transaction() as conn:
                if not fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                assignments, params = [], []
                if name is not None and _clean(name) != "":
                    ok, msg = validator.validate_name(name)
                    if not ok:
                        return False, msg
                    assignments.append("Name = ?")
                    params.append(_clean(name))
                if password:
                    ok, msg = validator.validate_password(password)
                    if not ok:
                        return False, msg
                    assignments.append("Password = ?")
                    params.append(encryptor.md5_hash(password))
                if tel is not None:
                    if _clean(tel) == "":
                        assignments.append("tel = NULL")
                    else:
                        ok, msg = validator.validate_tel(tel)
                        if not ok:
                            return False, msg
                        assignments.append("tel = ?")
                        params.append(_clean(tel))
                if not assignments:
                    return False, "No changes were entered."
                assignments.append("UpdateTime = CURRENT_TIMESTAMP")
                conn.execute(
                    f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                    tuple(params) + (sid,),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", sid, "User information updated")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        actor = auth_service.current_user
        if actor and actor.get("StudentId") == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                if not fetch_dicts(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    return False, "User not found."
                active = fetch_dicts(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["cnt"]
                if active:
                    return False, "This user still has borrowed books or active reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", sid, "User account deleted")
        return True, f"User '{sid}' deleted successfully."

    def set_admin_permission(self, student_id, is_admin):
        sid = _clean(student_id)
        actor = auth_service.current_user
        if actor and actor.get("StudentId") == sid and not is_admin:
            return False, "You cannot remove your own administrator rights."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError as exc:
            log_error("SET_PERMISSION", str(exc))
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_PERMISSION", sid, f"Role changed to {role}")
        return True, f"User '{sid}' is now a {role}."


user_service = UserService()
