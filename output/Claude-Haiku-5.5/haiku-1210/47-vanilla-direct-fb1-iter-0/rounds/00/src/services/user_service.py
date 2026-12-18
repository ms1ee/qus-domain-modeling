"""User account management service."""

import re

from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator, clean_text, blank_to_none

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"
_HASH_PATTERN = re.compile(r"[0-9a-fA-F]{32}")


def _actor():
    return auth_service.current_student_id() or "system"


class UserService:
    """CRUD operations and role management for user accounts."""

    @staticmethod
    def _exists(conn_or_none, student_id):
        rows = db_manager.execute_query(
            "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)
        )
        return bool(rows)

    def create_user(self, student_id, name, password, is_admin=False, tel=None,
                    password_is_hash=False):
        """Create an account. Returns (success, message)."""
        sid = clean_text(student_id)
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_tel(tel),
        ]
        if password_is_hash:
            raw_hash = clean_text(password)
            if not _HASH_PATTERN.fullmatch(raw_hash):
                return False, "Password hash must be 32 hexadecimal characters."
            stored_password = raw_hash.lower()
        else:
            checks.append(validator.validate_password(password))
            stored_password = encryptor.md5_hash(password)
        for ok, message in checks:
            if not ok:
                return False, message
        try:
            if self._exists(None, sid):
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, clean_text(name), stored_password, 1 if is_admin else 0, blank_to_none(tel)),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_CREATE", _actor(), f"student_id={sid} admin={bool(is_admin)}")
        return True, f"User '{clean_text(name)}' ({sid}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        ok, message = self.create_user(student_id, name, password, is_admin=False, tel=tel)
        if not ok:
            return False, message
        return True, (f"Registration successful! Welcome, {clean_text(name)}. "
                      f"Your student ID is {clean_text(student_id)}.")

    def get_user_by_id(self, student_id):
        """Return the user record (without password hash) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?",
                (clean_text(student_id),),
            )
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        sid = clean_text(student_id)
        updates = {}
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            updates["Name"] = clean_text(name)
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, message = validator.validate_tel(tel)
            if not ok:
                return False, message
            updates["tel"] = blank_to_none(tel)
        if not updates:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"No user with student ID '{sid}'."
                assignments = ", ".join(f"{column} = ?" for column in updates)
                db_manager.write(
                    conn,
                    f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    list(updates.values()) + [sid],
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", _actor(), f"student_id={sid} fields={sorted(updates)}")
        return True, f"User '{sid}' updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        """Grant or revoke the administrator role."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"No user with student ID '{sid}'."
                if not is_admin and rows[0]["IsAdmin"] == 1:
                    admins = db_manager.fetch(conn, "SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
                    if admins[0]["total"] <= 1:
                        return False, "Cannot remove the last administrator."
                db_manager.write(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE_CHANGE", _actor(), f"student_id={sid} role={role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete an account. Blocked while the user has active loans or reservations."""
        sid = clean_text(student_id)
        current = auth_service.current_user
        if current is not None and current["StudentId"] == sid:
            return False, "You cannot delete the account you are currently logged into."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.fetch(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"No user with student ID '{sid}'."
                active = db_manager.fetch(
                    conn,
                    "SELECT COUNT(*) AS total FROM user_book "
                    "WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if active[0]["total"] > 0:
                    return False, ("User still has active loans or reservations. "
                                   "Ask them to return books / cancel reservations first.")
                db_manager.write(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.write(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_DELETE", _actor(), f"student_id={sid}")
        return True, f"User '{sid}' and their circulation history were deleted."


user_service = UserService()
