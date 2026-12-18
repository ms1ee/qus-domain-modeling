"""User account management: registration, lookup, update, deletion and privileges."""
import hmac

from services.session import current_operator_id
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _public(row):
    """Return a user dict without the password hash."""
    if row is None:
        return None
    user = dict(row)
    user.pop("Password", None)
    user["IsAdmin"] = int(user.get("IsAdmin") or 0)
    return user


class UserService:
    """User CRUD and privilege management. Permission checks happen in the menus."""

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (student_id,)
            )
        except DatabaseError:
            return None
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [_public(row) for row in rows]

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS n FROM user")[0]["n"]
        except DatabaseError:
            return 0

    def _count_admins(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1")[0]["n"]
        except DatabaseError:
            return 0

    def verify_credentials(self, student_id, password):
        """Return the user (without password) when the credentials match, otherwise None."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return None
        if not rows:
            return None
        expected = rows[0]["Password"] or ""
        if not hmac.compare_digest(expected, encryptor.md5_hash(password or "")):
            return None
        return _public(rows[0])

    def register_user(self, student_id, name, password, tel=None):
        student_id = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip()
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(student_id) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (student_id, name, encryptor.md5_hash(password), tel or None),
            )
        except DatabaseError:
            return False, "Registration could not be saved. Please try again."
        log_operation("register", student_id, f"new regular account '{name}' created")
        return True, f"Registration successful. Welcome, {name}! Your student ID is {student_id}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None and name.strip():
            name = name.strip()
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(name)
            changed.append("name")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            tel = tel.strip()
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel or None)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update_user", current_operator_id(), f"user={student_id} changed={','.join(changed)}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if student_id == current_operator_id():
            return False, "You cannot delete the account you are logged in with."
        try:
            active = db_manager.execute_query(
                "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                (student_id,),
            )[0]["n"]
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        if active:
            return False, "This user has active loans or reservations. Return books first."
        if user["IsAdmin"] and self._count_admins() <= 1:
            return False, "Cannot delete the last administrator account."
        try:
            with db_manager.transaction() as tx:
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", current_operator_id(), f"deleted user={student_id}")
        return True, f"User {student_id} deleted successfully."

    def set_admin(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        is_admin = bool(is_admin)
        if bool(user["IsAdmin"]) == is_admin:
            return True, "No change: the user already has this privilege level."
        if not is_admin and student_id == current_operator_id():
            return False, "You cannot remove your own administrator privilege."
        if not is_admin and self._count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError:
            return False, "Privilege update failed due to a database error."
        log_operation("set_privilege", current_operator_id(), f"user={student_id} admin={is_admin}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"{student_id} is now {role}."


user_service = UserService()
