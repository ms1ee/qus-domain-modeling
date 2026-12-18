"""User account management: registration, lookup, update, deletion and roles."""
from services.borrow_service import cancel_reservation_row
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import current_actor, log_operation
from utils.validators import validator

DB_ERROR_MSG = "A database error occurred. Please try again later."


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    """Business logic for user accounts. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if sid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        ok, err = validator.validate_student_id(student_id)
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

        sid = str(student_id).strip()
        clean_name = str(name).strip()
        clean_tel = _clean(tel)
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), clean_tel),
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_REGISTER", sid, "regular user registered")
        return True, f"Registration successful! Student ID: {sid}, Name: {clean_name}. Your account is saved."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'leave unchanged'."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        fields, params = [], []
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            fields.append("Name = ?")
            params.append(str(name).strip())
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            fields.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, err = validator.validate_tel(tel)
            if not ok:
                return False, err
            fields.append("tel = ?")
            params.append(_clean(tel))
        if not fields:
            return False, "Nothing to update."
        fields.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(user["StudentId"])
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(fields)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_UPDATE", current_actor(), f"updated user {user['StudentId']}")
        return True, f"User {user['StudentId']} updated successfully."

    def _count_admins(self, conn):
        return db_manager.tx_query(conn, "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]

    def delete_user(self, student_id):
        """Delete a user. Blocked while the user still has unreturned books."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        sid = user["StudentId"]
        try:
            with db_manager.transaction() as conn:
                loans = db_manager.tx_query(
                    conn,
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["c"]
                if loans:
                    return False, f"User has {loans} unreturned book(s). The books must be returned first."
                if user["IsAdmin"] == 1 and self._count_admins(conn) <= 1:
                    return False, "Cannot delete the last administrator."
                reservations = db_manager.tx_query(
                    conn, "SELECT * FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                )
                for row in reservations:
                    cancel_reservation_row(conn, row)
                db_manager.tx_update(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_update(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, DB_ERROR_MSG
        log_operation("USER_DELETE", current_actor(), f"deleted user {sid}")
        return True, f"User {sid} has been deleted."

    def set_admin(self, student_id, is_admin):
        """Change a user's privilege level. Returns (success, message)."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        new_flag = 1 if is_admin else 0
        sid = user["StudentId"]
        if int(user["IsAdmin"] or 0) == new_flag:
            role = "an administrator" if new_flag else "a regular user"
            return False, f"User {sid} is already {role}."
        try:
            with db_manager.transaction() as conn:
                if new_flag == 0 and self._count_admins(conn) <= 1:
                    return False, "Cannot demote the last administrator."
                db_manager.tx_update(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (new_flag, sid),
                )
        except DatabaseError:
            return False, DB_ERROR_MSG
        role = "administrator" if new_flag else "regular user"
        log_operation("USER_ROLE", current_actor(), f"user {sid} set to {role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
