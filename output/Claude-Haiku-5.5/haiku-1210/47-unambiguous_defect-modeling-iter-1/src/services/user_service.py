"""User account management service."""
from typing import List, Optional

from models.entities import User
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _actor():
    from services.auth_service import auth_service  # lazy import to avoid circular import
    return auth_service.actor_id()


class UserService:
    def get_user_by_id(self, student_id) -> Optional[User]:
        if student_id is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> List[User]:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
            return rows[0]["cnt"] if rows else 0
        except DatabaseError:
            return 0

    def _count_admins(self) -> int:
        rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
        return rows[0]["cnt"] if rows else 0

    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Create an account with validated fields; the password is stored as an MD5 hash."""
        for ok, msg in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ):
            if not ok:
                return False, msg
        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = str(tel).strip() if tel and str(tel).strip() else None
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, clean_name, encryptor.md5_hash(password), 1 if is_admin else 0, clean_tel),
            )
        except DatabaseError:
            return False, "Could not create the account because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_CREATE", _actor(), f"user={sid} role={role}")
        return True, f"User '{clean_name}' ({sid}) created as {role}."

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = self.create_user(student_id, name, password, tel, is_admin=0)
        if not ok:
            return False, msg
        return True, (
            f"Registration successful! Welcome, {str(name).strip()}. "
            f"Your student ID is {str(student_id).strip()}."
        )

    def update_user(self, student_id, name=None, password=None, tel=None):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user.student_id)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", _actor(), f"user={user.student_id}")
        return True, f"User '{user.student_id}' information updated successfully."

    def set_user_role(self, student_id, is_admin):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if not is_admin and user.is_administrator and self._count_admins() <= 1:
            return False, "At least one administrator must remain in the system."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, user.student_id),
            )
        except DatabaseError:
            return False, "Role change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", _actor(), f"user={user.student_id} role={role}")
        return True, f"User '{user.student_id}' is now a {role}."

    def delete_user(self, student_id):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.is_administrator and self._count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            loans = db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (user.student_id,),
            )
            active = loans[0]["cnt"] if loans else 0
            if active:
                return False, f"Cannot delete: the user still has {active} book(s) on loan. Ask them to return the books first."
            with db_manager.transaction() as conn:
                reservations = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (user.student_id,),
                ).fetchall()
                for row in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = CASE WHEN NumBookinged > 0 THEN NumBookinged - 1 ELSE 0 END "
                        "WHERE BookId = ?",
                        (row["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (user.student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (user.student_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", _actor(), f"user={user.student_id}")
        return True, f"User '{user.student_id}' ({user.name}) has been deleted."


user_service = UserService()
