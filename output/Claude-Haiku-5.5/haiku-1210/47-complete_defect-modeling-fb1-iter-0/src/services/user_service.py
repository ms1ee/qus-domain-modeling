"""User account management: registration, CRUD and permission settings."""
from models.user import User
from utils.database import DatabaseError, db_manager, fetch_scalar
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class UserService:
    def __init__(self):
        self.db = db_manager

    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        for ok, message in (
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ):
            if not ok:
                return False, message
        name = clean_text(name)
        tel_value = clean_text(tel) or None
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            self.db.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name, encryptor.md5_hash(password), tel_value),
            )
        except DatabaseError:
            return False, "Registration failed because of a database error."
        log_operation("REGISTER", sid, "regular user registered")
        return True, f"Registration successful! Account '{sid}' has been created."

    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        try:
            rows = self.db.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = self.db.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(clean_text(name))
        if password is not None:
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, message = validator.validate_contact(tel)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(clean_text(tel) or None)
        if not assignments:
            return False, "No changes were specified."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            self.db.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("UPDATE_USER", sid, "profile updated")
        return True, "User information updated successfully."

    def delete_user(self, student_id, operator_id=None):
        sid = clean_text(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if operator_id is not None and sid == operator_id:
            return False, "You cannot delete the account you are currently logged in with."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with self.db.transaction() as conn:
                active = int(fetch_scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                ) or 0)
                if active:
                    return False, f"Cannot delete: the user still has {active} unreturned book(s)."
                reservations = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0 AND BorrowState = 0",
                    (sid,),
                ).fetchall()
                for row in reservations:
                    conn.execute(
                        "UPDATE book SET NumBookinged = MAX(0, NumBookinged - 1) WHERE BookId = ?",
                        (row[0],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed because of a database error. No changes were made."
        log_operation("DELETE_USER", operator_id or "system", f"user={sid} deleted")
        return True, f"User '{sid}' has been deleted."

    def set_permission(self, student_id, is_admin, operator_id=None):
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if operator_id is not None and sid == operator_id and not is_admin:
            return False, "You cannot remove your own administrator privileges."
        try:
            self.db.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Permission update failed because of a database error."
        role = "Administrator" if is_admin else "Regular User"
        log_operation("SET_PERMISSION", operator_id or "system", f"user={sid} role={role}")
        return True, f"'{sid}' is now a {role}."


user_service = UserService()
