"""User account management: registration, CRUD, privilege levels."""
from services.auth_service import auth_service
from utils.database import (
    DatabaseError,
    TransactionAbort,
    db_manager,
    fetch_all,
    fetch_one,
    renumber_reservation_queue,
)
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    def get_user_by_id(self, student_id):
        sid = validator.clean(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")

    def _create_user(self, student_id, name, password, tel, is_admin, success_message):
        sid = validator.clean(student_id)
        name_value = validator.clean(name)
        tel_value = validator.clean(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(name_value),
            validator.validate_password(password),
            validator.validate_contact(tel_value),
        )
        for ok, error in checks:
            if not ok:
                return False, error
        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name_value, encryptor.md5_hash(password), 1 if is_admin else 0,
                 tel_value or None),
            )
        except DatabaseError:
            return False, "Could not save the user due to a database error."
        log_operation("create_user", sid, f"administrator={bool(is_admin)}")
        return True, success_message

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user (password stored as MD5 hash)."""
        return self._create_user(
            student_id, name, password, tel, False,
            f"Registration successful! Welcome, {validator.clean(name)}. "
            f"Your student ID is {validator.clean(student_id)}.",
        )

    def admin_create_user(self, student_id, name, password, tel=None, is_admin=False):
        return self._create_user(
            student_id, name, password, tel, is_admin,
            f"User {validator.clean(student_id)} created successfully.",
        )

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields; None means 'keep the current value'."""
        sid = validator.clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params = [], []
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            assignments.append("Name = ?")
            params.append(validator.clean(name))
        if password:
            ok, error = validator.validate_password(password)
            if not ok:
                return False, error
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, error = validator.validate_contact(tel)
            if not ok:
                return False, error
            assignments.append("tel = ?")
            params.append(validator.clean(tel) or None)
        if not assignments:
            return False, "No changes were provided."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Could not update the user due to a database error."
        log_operation("update_user", sid, "user information updated")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator privileges."""
        sid = validator.clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if not is_admin and int(user.get("IsAdmin") or 0) == 1:
            admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
            if admins and admins[0]["cnt"] <= 1:
                return False, "Cannot remove administrator rights from the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, sid),
            )
        except DatabaseError:
            return False, "Could not change the privilege level due to a database error."
        log_operation("change_role", sid, f"administrator={bool(is_admin)}")
        role = "an administrator" if is_admin else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user after checking that no loans are outstanding."""
        sid = validator.clean(student_id)
        current = auth_service.current_user
        if current and current.get("StudentId") == sid:
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                user = fetch_one(conn, "SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise TransactionAbort("User not found.")
                if int(user["IsAdmin"] or 0) == 1:
                    admins = fetch_one(conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")["cnt"]
                    if admins <= 1:
                        raise TransactionAbort("Cannot delete the last administrator.")
                loans = fetch_one(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )["cnt"]
                if loans:
                    raise TransactionAbort(
                        f"This user still has {loans} borrowed book(s). They must return them first."
                    )
                queued = fetch_all(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for row in queued:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ? AND NumBookinged > 0",
                        (row["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for row in queued:
                    renumber_reservation_queue(conn, row["BookId"])
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except TransactionAbort as exc:
            return False, exc.message
        except DatabaseError:
            return False, "Could not delete the user due to a database error."
        log_operation("delete_user", current.get("StudentId") if current else "system",
                      f"deleted_user={sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
