"""User account management: registration, query, update, deletion and permissions."""
from __future__ import annotations

from models.user import User
from utils.database import db_manager, fetch_one, DB_ERRORS
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator, clean_text


class UserService:
    # ----- creation -----
    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        return self._create_user(student_id, name, password, tel, False, "self-registration")

    def create_user(self, student_id, name, password, tel=None, is_admin=False, operator="admin"):
        """Create a user on behalf of an administrator."""
        return self._create_user(student_id, name, password, tel, bool(is_admin), operator)

    def _create_user(self, student_id, name, password, tel, is_admin, operator):
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        checks = [
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel or ""),
        ]
        for ok, error in checks:
            if not ok:
                return False, error
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (student_id,)):
                    return False, "This student ID is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                    (student_id, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel),
                )
        except DB_ERRORS as exc:
            log_error("register", f"{student_id}: {exc}")
            return False, "Registration failed because of a database error. Please try again."
        log_operation("register", operator, f"created user {student_id}")
        return True, f"User '{name}' ({student_id}) registered successfully."

    # ----- queries -----
    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (clean_text(student_id),))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        return [User.from_row(r) for r in
                db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")]

    def search_users(self, keyword) -> list:
        keyword = clean_text(keyword).replace("!", "!!").replace("%", "!%").replace("_", "!_")
        pattern = f"%{keyword}%"
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId LIKE ? ESCAPE '!' OR Name LIKE ? ESCAPE '!' ORDER BY StudentId",
            (pattern, pattern),
        )
        return [User.from_row(r) for r in rows]

    # ----- update -----
    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None = unchanged; tel '' clears it."""
        student_id = clean_text(student_id)
        if self.get_user_by_id(student_id) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            name = clean_text(name)
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(name)
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = clean_text(tel)
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(tel or None)
        if not assignments:
            return False, "No changes were provided."
        params.append(student_id)
        sql = f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?"
        if db_manager.execute_update(sql, params):
            log_operation("update_user", "admin", f"updated user {student_id}")
            return True, "User information updated successfully."
        return False, "Update failed because of a database error."

    # ----- permissions -----
    def set_permission(self, student_id, is_admin: bool):
        student_id = clean_text(student_id)
        new_value = 1 if is_admin else 0
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if row is None:
                    return False, "User not found."
                if int(row["IsAdmin"] or 0) == new_value:
                    return True, "The user already has this permission level."
                if new_value == 0 and self._admin_count(conn) <= 1:
                    return False, "Cannot remove the role of the last administrator."
                conn.execute("UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (new_value, student_id))
        except DB_ERRORS as exc:
            log_error("permission", f"{student_id}: {exc}")
            return False, "Permission change failed because of a database error."
        log_operation("permission", "admin", f"{student_id} is_admin={bool(new_value)}")
        role = "administrator" if new_value else "regular user"
        return True, f"User {student_id} is now a {role}."

    # ----- deletion -----
    def delete_user(self, student_id):
        student_id = clean_text(student_id)
        try:
            with db_manager.transaction() as conn:
                row = fetch_one(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,))
                if row is None:
                    return False, "User not found."
                loans = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                                  (student_id,))
                if int(loans["cnt"]) > 0:
                    return False, "This user still has books on loan. Their books must be returned first."
                if int(row["IsAdmin"] or 0) == 1 and self._admin_count(conn) <= 1:
                    return False, "Cannot delete the last administrator."
                reservations = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (student_id,),
                ).fetchall()
                for res in reservations:
                    conn.execute("UPDATE book SET NumBookinged = MAX(NumBookinged - 1, 0) WHERE BookId = ?",
                                 (res["BookId"],))
                    conn.execute(
                        "UPDATE user_book SET BookingState = BookingState - 1 "
                        "WHERE BookId = ? AND BorrowState = 0 AND BookingState > ?",
                        (res["BookId"], res["BookingState"]),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DB_ERRORS as exc:
            log_error("delete_user", f"{student_id}: {exc}")
            return False, "Deletion failed because of a database error."
        log_operation("delete_user", "admin", f"deleted user {student_id}")
        return True, f"User {student_id} and their circulation records were deleted."

    @staticmethod
    def _admin_count(conn) -> int:
        row = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return int(row["cnt"])


user_service = UserService()
