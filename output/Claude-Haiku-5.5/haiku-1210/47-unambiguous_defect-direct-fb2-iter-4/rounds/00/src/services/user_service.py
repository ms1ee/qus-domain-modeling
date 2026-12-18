"""User account management: registration, lookup, update, role change and deletion."""
from services.auth_service import auth_service
from services.circulation_utils import release_reservation
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

GENERIC_DB_ERROR = "A database error occurred. Please try again."


def _text(value) -> str:
    return "" if value is None else str(value).strip()


class UserService:
    """CRUD operations on user accounts."""

    def register_user(self, student_id, name, password, tel=None):
        sid = _text(student_id)
        nm = _text(name)
        pw = "" if password is None else str(password)
        contact = _text(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(pw),
            validator.validate_contact(contact),
        )
        for ok, err in checks:
            if not ok:
                return False, err
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(pw), contact or None),
            )
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("USER_REGISTER", sid, "regular user account created")
        return True, "Registration successful. You can now log in with your student ID and password."

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        try:
            return db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def user_count(self) -> int:
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates = {}
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            updates["Name"] = _text(name)
        if password is not None and str(password) != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, err = validator.validate_contact(tel)
            if not ok:
                return False, err
            updates["tel"] = _text(tel) or None
        if not updates:
            return False, "No changes were provided."
        set_clause = ", ".join(f"{column} = ?" for column in updates)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (*updates.values(), sid),
            )
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("USER_UPDATE", auth_service.current_student_id(), f"user {sid} updated: {', '.join(updates)}")
        return True, f"User {sid} was updated successfully."

    def set_user_role(self, student_id, is_admin: bool):
        sid = _text(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        new_flag = 1 if is_admin else 0
        if int(target.get("IsAdmin") or 0) == new_flag:
            return True, "No change: the user already has that role."
        try:
            with db_manager.transaction() as tx:
                if new_flag == 0:
                    admins = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        raise BusinessError("At least one administrator must remain in the system.")
                tx.update(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (new_flag, sid),
                )
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        role = "an administrator" if new_flag else "a regular user"
        log_operation("ROLE_CHANGE", auth_service.current_student_id(), f"user {sid} is now {role}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        sid = _text(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        if sid == auth_service.current_student_id():
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as tx:
                if int(target.get("IsAdmin") or 0) == 1:
                    admins = tx.query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
                    if admins <= 1:
                        raise BusinessError("The last administrator cannot be deleted.")
                active = tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                )[0]["c"]
                if active:
                    raise BusinessError(
                        f"User still has {active} unreturned book(s). Return them before deleting the account."
                    )
                reserved = tx.query(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                )
                for row in reserved:
                    release_reservation(tx, sid, row["BookId"])
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except BusinessError as exc:
            return False, str(exc)
        except DatabaseError:
            return False, GENERIC_DB_ERROR
        log_operation("USER_DELETE", auth_service.current_student_id(), f"user {sid} deleted")
        return True, f"User {sid} was deleted."


user_service = UserService()
