"""User management: registration, lookup, update, role change and deletion."""
from models.user import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


def _operator():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import operator_id
    return operator_id()


class UserService:
    """CRUD operations on user accounts. Permission checks are done by the menus."""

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

    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return rows[0]["cnt"] if rows else 0

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = clean_text(student_id)
        name_text = clean_text(name)
        tel_text = clean_text(tel) or None
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_tel(tel_text or ""),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), tel_text),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error. Please try again."
        log_operation("register user", sid, f"name={name_text}")
        return True, f"Registration successful! Your student ID is {sid}. You can now log in."

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. Fields left as None are unchanged."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(clean_text(name))
            changed.append("name")
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(clean_text(tel) or None)
            changed.append("contact")
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were provided."
        params.append(sid)
        try:
            db_manager.execute_update(
                "UPDATE user SET " + ", ".join(assignments) + " WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update user", _operator(), f"student_id={sid}, fields={','.join(changed)}")
        return True, f"User '{sid}' updated successfully."

    def set_admin(self, student_id, is_admin):
        """Grant or revoke administrator privileges. Returns (success, message)."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if user.is_administrator == bool(target):
            return False, f"User '{sid}' already has this role ({user.role_name})."
        try:
            if target == 0 and self.count_admins() <= 1:
                return False, "Cannot remove the last administrator."
            db_manager.execute_update("UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (target, sid))
        except DatabaseError:
            return False, "Role change failed due to a database error."
        role = "Administrator" if target else "Regular User"
        log_operation("change role", _operator(), f"student_id={sid}, new_role={role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete a user with no active loans or reservations. Returns (success, message)."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        result = (False, "Deletion failed.")
        try:
            if user.is_administrator and self.count_admins() <= 1:
                return False, "Cannot delete the last administrator."
            with db_manager.transaction() as conn:
                active = db_manager.fetch_all(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )[0]["cnt"]
                if active:
                    result = (False, f"User has {active} active loan(s) or reservation(s). "
                                     "They must be returned or cancelled first.")
                else:
                    db_manager.run(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                    db_manager.run(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
                    result = (True, f"User '{sid}' has been deleted.")
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        if result[0]:
            log_operation("delete user", _operator(), f"deleted student_id={sid}")
        return result


user_service = UserService()
