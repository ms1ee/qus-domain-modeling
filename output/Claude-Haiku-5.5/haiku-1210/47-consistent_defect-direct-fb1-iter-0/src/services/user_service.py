"""User account management: registration, queries, updates, privileges and deletion."""

import sqlite3

from services.auth_service import auth_service
from services.borrow_service import cancel_waiting_reservation
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import clean_text, validator


class UserService:
    """Operations on user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        nm = clean_text(name)
        tel_text = clean_text(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(password),
            validator.validate_tel(tel_text),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        ok = db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, nm, encryptor.md5_hash(password), tel_text or None))
        if not ok:
            return False, "Registration failed due to a database error."
        log_operation("REGISTER", sid, f"new user registered (name={nm})")
        return True, f"Registration successful! Welcome, {nm}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        """Return the user record (including the MD5 password hash) or None."""
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime FROM user WHERE StudentId = ?",
            (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (including the MD5 password hash)."""
        return db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId")

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update a user's name, password and/or contact. Blank values mean 'unchanged'."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if clean_text(name):
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(clean_text(name))
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if clean_text(tel):
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(clean_text(tel))
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        ok = db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        if not ok:
            return False, "Update failed due to a database error."
        if auth_service.current_user and auth_service.current_student_id() == sid:
            auth_service.refresh_current_user()
        log_operation("UPDATE_USER", auth_service.current_student_id(), f"updated user {sid}")
        return True, f"User {sid} updated successfully."

    def set_privilege(self, student_id, is_admin):
        """Grant or revoke administrator privilege. Returns (bool, message)."""
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return False, "The user already has this privilege level."
        if target == 0:
            admins = db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
            if admins and int(admins[0]["c"]) <= 1:
                return False, "Cannot remove the last administrator."
        ok = db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", (target, sid))
        if not ok:
            return False, "Update failed due to a database error."
        if auth_service.current_user and auth_service.current_student_id() == sid:
            auth_service.refresh_current_user()
        role = "administrator" if target else "regular user"
        log_operation("CHANGE_PRIVILEGE", auth_service.current_student_id(), f"{sid} set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete a user. Blocked while the user still has borrowed books."""
        sid = clean_text(student_id)
        try:
            with db_manager.transaction() as cur:
                rows = db_manager.fetch(cur, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, "User not found."
                active = db_manager.fetch(
                    cur, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active[0]["c"] > 0:
                    return False, "This user still has borrowed books. They must be returned first."
                if int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = db_manager.fetch(cur, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")
                    if admins[0]["c"] <= 1:
                        return False, "Cannot delete the last administrator."
                waiting = db_manager.fetch(
                    cur, "SELECT LoanId, BookId, BookingState FROM user_book WHERE StudentId = ? "
                         "AND BorrowState = 0 AND BookingState > 0 ORDER BY BookingState DESC", (sid,))
                for row in waiting:
                    cancel_waiting_reservation(cur, row["LoanId"], row["BookId"], row["BookingState"])
                cur.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                cur.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("DELETE_USER", auth_service.current_student_id(), f"deleted user {sid}")
            return True, f"User {sid} deleted successfully."
        except sqlite3.Error as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."


user_service = UserService()
