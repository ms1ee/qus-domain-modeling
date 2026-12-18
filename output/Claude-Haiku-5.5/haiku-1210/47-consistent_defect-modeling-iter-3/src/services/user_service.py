"""User account management (no permission checks; menus enforce roles)."""
from models.user import User
from services.inventory_service import inventory_service
from utils.database import DatabaseOperationError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


class UserService:
    def _operator(self) -> str:
        from services.auth_service import auth_service  # lazy import avoids a circular import
        return auth_service.current_operator()

    def register_user(self, student_id, name, password, tel=None):
        sid = clean_text(student_id)
        nm = clean_text(name)
        tl = clean_text(tel)
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(nm)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        if tl is not None:
            ok, err = validator.validate_tel(tl)
            if not ok:
                return False, err
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(password), tl),
            )
        except DatabaseOperationError:
            return False, "Registration failed because of a database error. Please try again."
        log_operation("USER_REGISTER", self._operator(), f"Registered user {sid}")
        return True, f"Registration successful! Welcome, {nm} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if sid is None:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseOperationError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self) -> list:
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseOperationError:
            return []
        return [User.from_row(r) for r in rows]

    def count_users(self) -> int:
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user"))
        except DatabaseOperationError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = clean_text(student_id)
        if sid is None or self.get_user_by_id(sid) is None:
            return False, f"No user found with student ID '{sid}'."
        assignments, params, changed = [], [], []
        if name is not None:
            value = clean_text(name)
            ok, err = validator.validate_name(value)
            if not ok:
                return False, err
            assignments.append("Name = ?")
            params.append(value)
            changed.append("name")
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if tel is not None:
            value = clean_text(tel)
            if value is None:
                assignments.append("tel = NULL")
            else:
                ok, err = validator.validate_tel(value)
                if not ok:
                    return False, err
                assignments.append("tel = ?")
                params.append(value)
            changed.append("contact")
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseOperationError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", self._operator(), f"Updated user {sid}: {', '.join(changed)}")
        return True, f"User {sid} updated successfully."

    def delete_user(self, student_id):
        sid = clean_text(student_id)
        if sid is None or self.get_user_by_id(sid) is None:
            return False, f"No user found with student ID '{sid}'."
        if self._operator() == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.lock:
                active = db_manager.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )
                if active:
                    return False, (f"User {sid} still has {active} unreturned book(s). "
                                   "Return the books before deleting the account.")
                reservations = db_manager.execute_query(
                    "SELECT Id, BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                )
                by_book = {}
                for row in reservations:
                    by_book.setdefault(row["BookId"], []).append(row["Id"])
                statements = []
                for book_id, ids in by_book.items():
                    statements.extend(inventory_service.release_reservations(book_id, ids))
                statements.append(("DELETE FROM user_book WHERE StudentId = ?", (sid,)))
                statements.append(("DELETE FROM user WHERE StudentId = ?", (sid,)))
                db_manager.execute_transaction(statements)
        except DatabaseOperationError:
            return False, "Deletion failed because of a database error. No changes were made."
        log_operation("USER_DELETE", self._operator(), f"Deleted user {sid} and their history")
        return True, f"User {sid} has been deleted."

    def set_admin_flag(self, student_id, is_admin):
        sid = clean_text(student_id)
        user = self.get_user_by_id(sid) if sid else None
        if user is None:
            return False, f"No user found with student ID '{sid}'."
        new_value = 1 if is_admin else 0
        if self._operator() == sid and new_value == 0:
            return False, "You cannot remove your own administrator privileges."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_value, sid),
            )
        except DatabaseOperationError:
            return False, "Could not change the privilege level because of a database error."
        role = "Administrator" if new_value else "Regular User"
        log_operation("USER_PRIVILEGE", self._operator(), f"Set {sid} role to {role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
