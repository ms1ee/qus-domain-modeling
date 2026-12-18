"""User account management service."""
from models.user import User
from services.auth_service import auth_service
from services.circulation_utils import count_active_loans, release_reservation
from utils.database import DatabaseError, TransactionAbort, db_manager, fetch_all, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return None if value is None or str(value).strip() == "" else str(value).strip()


class UserService:
    """CRUD operations and role management for user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = "" if student_id is None else str(student_id).strip()
        ok, err = validator.validate_student_id(sid)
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
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, str(name).strip(), encryptor.md5_hash(password), _clean(tel)),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("REGISTER", sid, f"name={str(name).strip()}")
        return True, f"Registration successful! Your student ID is {sid}. Please log in."

    def get_user_by_id(self, student_id):
        sid = "" if student_id is None else str(student_id).strip()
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
        return [User.from_row(r) for r in rows]

    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user")
        return int(rows[0]["n"])

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = "" if student_id is None else str(student_id).strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        sets, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            sets.append("Name = ?")
            params.append(name.strip())
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            sets.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            sets.append("tel = ?")
            params.append(_clean(tel))
        if not sets:
            return False, "No changes were specified."
        sets.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("UPDATE_USER", auth_service.current_user, f"user={sid}")
        return True, f"User {sid} updated successfully."

    def change_password(self, student_id, old_password, new_password):
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if user.password != encryptor.md5_hash(old_password or ""):
            return False, "Current password is incorrect."
        ok, err = validator.validate_password(new_password)
        if not ok:
            return False, err
        try:
            db_manager.execute_update(
                "UPDATE user SET Password = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (encryptor.md5_hash(new_password), user.studentId),
            )
        except DatabaseError:
            return False, "Password change failed due to a database error."
        log_operation("CHANGE_PASSWORD", user.studentId, "password changed")
        return True, "Password changed successfully."

    def delete_user(self, student_id):
        sid = "" if student_id is None else str(student_id).strip()
        current = auth_service.current_user
        if current is not None and current.studentId == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                    raise TransactionAbort("User not found.")
                if count_active_loans(conn, sid) > 0:
                    raise TransactionAbort(
                        "This user still has books on loan. The books must be returned first."
                    )
                reserved = fetch_all(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for row in reserved:
                    release_reservation(conn, sid, row["BookId"])
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except TransactionAbort as exc:
            return False, str(exc)
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("DELETE_USER", current, f"deleted user={sid}")
        return True, f"User {sid} has been deleted."

    def set_user_privilege(self, student_id, is_admin):
        sid = "" if student_id is None else str(student_id).strip()
        current = auth_service.current_user
        if current is not None and current.studentId == sid and not is_admin:
            return False, "You cannot revoke your own administrator privilege."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Privilege update failed due to a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_PRIVILEGE", current, f"user={sid} role={role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
