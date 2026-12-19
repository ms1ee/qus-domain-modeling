"""User management: registration, lookup, update, role changes and deletion."""
from models.entities import User
from utils.database import DB_ERROR_MESSAGE, DatabaseError, db_manager, db_safe
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _db_failure():
    return (False, DB_ERROR_MESSAGE)


def _clean(value):
    return "" if value is None else str(value).strip()


def _current_operator():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import auth_service
    user = auth_service.current_user
    return user.student_id if user else "anonymous"


class UserService:
    """CRUD operations on user accounts. Permission checks are performed by the menus."""

    @db_safe(_db_failure)
    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        name = _clean(name)
        tel = _clean(tel) or None

        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err

        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."

        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name, encryptor.md5_hash(password), tel),
        )
        log_operation("USER_REGISTER", sid, f"New user registered: name={name}")
        return True, f"Registration successful! Welcome, {name}. Your student ID is {sid}."

    @db_safe(lambda: None)
    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return User.from_row(rows[0]) if rows else None

    @db_safe(lambda: [])
    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY IsAdmin DESC, StudentId")
        return [User.from_row(r) for r in rows]

    @db_safe(_db_failure)
    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        assignments, params, changed = [], [], []
        if name is not None:
            name = _clean(name)
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(name)
            changed.append("name")
        if tel is not None:
            tel = _clean(tel)
            if tel:
                ok, err = validator.validate_tel(tel)
                if not ok:
                    return False, err
            assignments.append("tel = ?")
            params.append(tel or None)
            changed.append("contact")
        if password:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")

        if not assignments:
            return False, "No changes were specified."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params),
        )
        log_operation("USER_UPDATE", _current_operator(), f"Updated user {sid}: {', '.join(changed)}")
        return True, f"User '{sid}' updated successfully."

    @db_safe(_db_failure)
    def set_user_role(self, student_id, is_admin, operator_id=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if operator_id and sid == _clean(operator_id) and not is_admin:
            return False, "You cannot remove your own administrator rights."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE_CHANGE", operator_id or _current_operator(), f"{sid} set to {role}")
        return True, f"User '{sid}' is now a {role}."

    @db_safe(_db_failure)
    def delete_user(self, student_id, operator_id=None):
        sid = _clean(student_id)
        if operator_id and sid == _clean(operator_id):
            return False, "You cannot delete the account you are logged in with."
        with db_manager.transaction() as cur:
            cur.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
            if cur.fetchone() is None:
                return False, "User not found."
            cur.execute(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (sid,),
            )
            if cur.fetchone()["cnt"] > 0:
                return False, "This user still has active loans or reservations. Return the books first."
            cur.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            cur.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("USER_DELETE", operator_id or _current_operator(), f"Deleted user {sid}")
        return True, f"User '{sid}' deleted successfully."


user_service = UserService()
