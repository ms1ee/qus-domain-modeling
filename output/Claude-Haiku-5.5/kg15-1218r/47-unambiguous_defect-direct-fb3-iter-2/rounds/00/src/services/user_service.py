"""User account management service."""
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations and privilege management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        name_clean = _clean(name)
        contact = _clean(tel)

        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(name_clean)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        ok, err = validator.validate_contact(contact)
        if not ok:
            return False, err
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."

        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_clean, encryptor.md5_hash(password), contact or None),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("register", sid, f"name={name_clean}")
        return True, f"Registration successful! Welcome, {name_clean} (student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users without password hashes."""
        try:
            return db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            updates.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_contact(tel)
            if not ok:
                return False, err
            updates.append("tel = ?")
            params.append(_clean(tel) or None)
        if not updates:
            return False, "No changes were specified."
        updates.append("UpdateTime = CURRENT_TIMESTAMP")
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(updates)} WHERE StudentId = ?",
                tuple(params + [sid]),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("update_user", sid, "profile updated")
        return True, f"User {sid} was updated successfully."

    def set_admin_flag(self, student_id, is_admin, operator_id=None):
        sid = _clean(student_id)
        if operator_id is not None and _clean(operator_id) == sid:
            return False, "You cannot change your own privilege level."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("set_privilege", operator_id or "system", f"user={sid} admin={bool(flag)}")
        role = "an administrator" if flag else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id, operator_id=None):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if operator_id is not None and _clean(operator_id) == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            rows = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
            )
            active = rows[0]["cnt"] if rows else 0
            if active:
                return False, f"User {sid} still has {active} unreturned book(s) and cannot be deleted."
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", operator_id or "system", f"user={sid}")
        return True, f"User {sid} was deleted."


user_service = UserService()
