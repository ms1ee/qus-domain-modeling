"""User account management (registration, CRUD, privilege settings)."""
from services.auth_service import auth_service
from services.errors import BusinessError, guarded
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator


def _operator():
    return auth_service.current_student_id() or "system"


class UserService:
    """CRUD operations on the user table. Permission checks happen in the menus."""

    def register_user(self, student_id, name, password, tel=None):
        def _do():
            sid = clean_text(student_id)
            nm = clean_text(name)
            contact = clean_text(tel)
            ok, msg = validator.validate_student_id(sid)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_name(nm)
            if not ok:
                raise BusinessError(msg)
            ok, msg = validator.validate_password(password)
            if not ok:
                raise BusinessError(msg)
            if contact:
                ok, msg = validator.validate_contact(contact)
                if not ok:
                    raise BusinessError(msg)
            if self.get_user_by_id(sid) is not None:
                raise BusinessError("This student ID is already registered.")
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, nm, encryptor.md5_hash(password), contact or None),
            )
            log_operation("USER_REGISTER", sid, "new regular user registered")
            return "Registration successful. You can now log in with your student ID."

        return guarded("USER_REGISTER", _do)

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (clean_text(student_id),)
        )
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")

    def get_user_count(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS c FROM user")
        return rows[0]["c"] if rows else 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None means 'keep current value'."""
        sid = clean_text(student_id)

        def _do():
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                if name is None and password is None and tel is None:
                    raise BusinessError("No changes were provided.")
                new_name = user["Name"]
                new_password = user["Password"]
                new_tel = user["tel"]
                if name is not None:
                    new_name = clean_text(name)
                    ok, msg = validator.validate_name(new_name)
                    if not ok:
                        raise BusinessError(msg)
                if password is not None:
                    ok, msg = validator.validate_password(password)
                    if not ok:
                        raise BusinessError(msg)
                    new_password = encryptor.md5_hash(password)
                if tel is not None:
                    contact = clean_text(tel)
                    if contact:
                        ok, msg = validator.validate_contact(contact)
                        if not ok:
                            raise BusinessError(msg)
                    new_tel = contact or None
                tx.update(
                    "UPDATE user SET Name = ?, Password = ?, tel = ? WHERE StudentId = ?",
                    (new_name, new_password, new_tel, sid),
                )
            log_operation("USER_UPDATE", _operator(), f"user_id={sid}")
            return "User information updated successfully."

        return guarded("USER_UPDATE", _do)

    def delete_user(self, student_id):
        """Delete a user. Refused while the user has active loans or reservations."""
        sid = clean_text(student_id)

        def _do():
            if auth_service.current_student_id() == sid:
                raise BusinessError("You cannot delete the account you are logged in with.")
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                active = tx.one(
                    "SELECT COUNT(*) AS c FROM user_book "
                    "WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )["c"]
                if active > 0:
                    raise BusinessError(
                        "This user still has active loans or reservations. Resolve them first."
                    )
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("USER_DELETE", _operator(), f"user_id={sid}")
            return "User deleted successfully."

        return guarded("USER_DELETE", _do)

    def set_admin_flag(self, student_id, is_admin):
        """Grant (True) or revoke (False) administrator privileges."""
        sid = clean_text(student_id)

        def _do():
            with db_manager.transaction() as tx:
                user = tx.one("SELECT * FROM user WHERE StudentId = ?", (sid,))
                if user is None:
                    raise BusinessError("User not found.")
                currently_admin = int(user["IsAdmin"] or 0) == 1
                if not is_admin and currently_admin:
                    if auth_service.current_student_id() == sid:
                        raise BusinessError("You cannot revoke your own administrator privilege.")
                    admins = tx.one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                    if admins <= 1:
                        raise BusinessError("At least one administrator must remain in the system.")
                tx.update(
                    "UPDATE user SET IsAdmin = ? WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
            if auth_service.current_student_id() == sid:
                auth_service.refresh_current_user()
            log_operation(
                "USER_PRIVILEGE", _operator(),
                f"user_id={sid}, admin={'yes' if is_admin else 'no'}",
            )
            role = "administrator" if is_admin else "regular user"
            return f"User '{sid}' is now a {role}."

        return guarded("USER_PRIVILEGE", _do)


user_service = UserService()
