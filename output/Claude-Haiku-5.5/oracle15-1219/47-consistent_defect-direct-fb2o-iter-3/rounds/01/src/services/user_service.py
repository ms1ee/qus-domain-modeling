"""User account management: registration, queries, updates, roles and deletion."""
from services.auth_service import auth_service
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _text(value) -> str:
    return "" if value is None else str(value).strip()


def _optional(value):
    text = _text(value)
    return text if text else None


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        # Student ID is validated as entered (spaces are not silently removed).
        sid = "" if student_id is None else str(student_id)
        uname = _text(name)
        contact = _optional(tel)
        for valid, error in (
            validator.validate_student_id(sid),
            validator.validate_name(uname),
            validator.validate_password(password),
            validator.validate_tel(contact),
        ):
            if not valid:
                return False, error
        try:
            existing = db_manager.execute_query(
                "SELECT StudentId, Password FROM user WHERE StudentId = ?", (sid,)
            )
            if existing and existing[0]["Password"]:
                return False, "This student ID is already registered."
            if existing:
                # Complete an account that was created implicitly by borrowing.
                db_manager.execute_update(
                    "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (uname, encryptor.md5_hash(password), contact, sid),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), contact),
                )
        except DatabaseError:
            return False, "Registration failed due to a database error."
        log_operation("register_user", sid, "account created")
        return True, f"Registration successful for {uname} (Student ID: {sid}). You can now log in."

    def get_user_by_id(self, student_id):
        sid = _text(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self) -> list:
        try:
            return db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = _text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments = {}
        if name is not None:
            uname = _text(name)
            valid, error = validator.validate_name(uname)
            if not valid:
                return False, error
            assignments["Name"] = uname
        if tel is not None:
            contact = _optional(tel)
            valid, error = validator.validate_tel(contact)
            if not valid:
                return False, error
            assignments["tel"] = contact
        if password is not None:
            valid, error = validator.validate_password(password)
            if not valid:
                return False, error
            assignments["Password"] = encryptor.md5_hash(password)
        if not assignments:
            return False, "No changes were provided."
        set_clause = ", ".join(f"{column} = ?" for column in assignments)
        params = list(assignments.values()) + [sid]
        try:
            db_manager.execute_update(
                f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                params,
            )
        except DatabaseError:
            return False, "Update failed due to a database error."
        log_operation("update_user", auth_service.actor(), f"user={sid} fields={sorted(assignments)}")
        return True, "User information updated successfully."

    def _admin_count(self) -> int:
        return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])

    def set_user_role(self, student_id, is_admin: bool):
        sid = _text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user.get("IsAdmin") or 0) == target:
            return True, "No change: the user already has this role."
        try:
            if target == 0 and self._admin_count() <= 1:
                return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid),
            )
        except DatabaseError:
            return False, "Role change failed due to a database error."
        log_operation("set_user_role", auth_service.actor(), f"user={sid} admin={target}")
        role = "an administrator" if target else "a regular user"
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        sid = _text(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if auth_service.current_user and auth_service.current_user["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            if int(user.get("IsAdmin") or 0) == 1 and self._admin_count() <= 1:
                return False, "At least one administrator must remain in the system."
            records = int(
                db_manager.execute_query("SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ?", (sid,))[0]["c"]
            )
            if records:
                return False, "This user has circulation records and cannot be deleted."
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            log_error("delete_user", str(exc))
            return False, "Deletion failed due to a database error."
        log_operation("delete_user", auth_service.actor(), f"user={sid} deleted")
        return True, f"User {sid} has been deleted."


user_service = UserService()
