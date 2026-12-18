"""User service: registration, account CRUD and privilege management."""
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator
from services.auth_service import auth_service
from services.borrow_service import cancel_reservation_in_tx

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _text(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class UserService:
    """Manages user accounts. Administrator checks are performed by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        """Create a regular user account. Returns (success, message)."""
        sid = _text(student_id)
        user_name = _text(name)
        contact = _text(tel) or None
        checks = [
            validator.validate_student_id(sid),
            validator.validate_name(user_name),
            validator.validate_password(password),
            validator.validate_tel(contact),
        ]
        for valid, error in checks:
            if not valid:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, user_name, encryptor.md5_hash(password), contact))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "new account created")
        return True, "Registration successful! Your account has been saved."

    def get_user_by_id(self, student_id):
        """Return the user record (without password hash) or None."""
        try:
            rows = db_manager.execute_query(
                f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (_text(student_id),))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        """Return all users (without password hashes), ordered by student ID."""
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the name, password and/or contact of a user. Returns (success, message)."""
        sid = _text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            valid, error = validator.validate_name(name)
            if not valid:
                return False, error
            assignments.append("Name = ?")
            params.append(_text(name))
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            contact = _text(tel) or None
            valid, error = validator.validate_tel(contact)
            if not valid:
                return False, error
            assignments.append("tel = ?")
            params.append(contact)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", _operator(), f"target={sid}")
        return True, "User information updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = _text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        current = auth_service.current_user
        if not is_admin and current and current["StudentId"] == sid:
            return False, "You cannot remove your own administrator rights."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("SET_ROLE", _operator(), f"target={sid} admin={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user after checking there are no active loans. Returns (success, message)."""
        sid = _text(student_id)
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        try:
            with db_manager.transaction() as conn:
                active = db_manager.tx_fetchone(
                    conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))
                if active["cnt"] > 0:
                    raise BusinessRuleError("The user still has books on loan. Return them before deleting the account.")
                reservations = db_manager.tx_fetchall(
                    conn, "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,))
                for reservation in reservations:
                    cancel_reservation_in_tx(conn, sid, reservation["BookId"])
                db_manager.tx_exec(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.tx_exec(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("DELETE_USER", _operator(), f"target={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
