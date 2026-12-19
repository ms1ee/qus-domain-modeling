"""User management service: registration, lookup, update, permissions and deletion."""
import re

from models.user import User
from services.borrow_service import remove_reservation_in
from services.errors import BusinessError
from utils.database import DatabaseError, db_manager, query_in, update_in
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator

MD5_RE = re.compile(r"^[0-9a-fA-F]{32}$")


class UserService:
    """Provides user CRUD and permission operations. Callers check administrator rights."""

    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        except DatabaseError as exc:
            log_error("get_user_by_id", str(exc))
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError as exc:
            log_error("get_all_users", str(exc))
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"])
        except DatabaseError:
            return 0

    def authenticate(self, student_id, password):
        """Return the user if the credentials match (MD5 comparison), otherwise None."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return None
        if user.password == encryptor.md5_hash(password):
            return user
        return None

    def add_user(self, student_id, name, password, is_admin=0, tel=None, password_is_hash=False):
        """Create a user. password_is_hash=True means the value is already an MD5 digest (used by imports)."""
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip() or None

        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        if password_is_hash:
            if not MD5_RE.match(password or ""):
                return False, "Stored password hash must be a 32-character MD5 digest."
            password_hash = password.lower()
        else:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            password_hash = encryptor.md5_hash(password)
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
        if is_admin not in (0, 1):
            return False, "Administrator flag must be 0 or 1."

        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
                (sid, name, password_hash, int(is_admin), tel),
            )
        except DatabaseError as exc:
            return False, str(exc)

        log_operation("add_user", sid, f"user '{name}' created with role={'admin' if is_admin else 'user'}")
        return True, f"User '{name}' (Student ID: {sid}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user."""
        ok, msg = self.add_user(student_id, name, password, is_admin=0, tel=tel)
        if not ok:
            return False, msg
        return True, f"Registration successful! Your account (Student ID: {student_id.strip()}) has been created. Please log in."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None (or blank for name/password) keeps the current value."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."

        new_name = user.name
        if name is not None and name.strip():
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            new_name = name.strip()

        new_hash = user.password
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            new_hash = encryptor.md5_hash(password)

        new_tel = user.tel
        if tel is not None:
            if tel.strip() == "":
                new_tel = None
            else:
                ok, msg = validator.validate_tel(tel)
                if not ok:
                    return False, msg
                new_tel = tel.strip()

        try:
            db_manager.execute_update(
                "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (new_name, new_hash, new_tel, user.student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", user.student_id, "user information updated")
        return True, "User information updated successfully."

    def set_admin_permission(self, student_id, is_admin, actor_id=None):
        """Grant or revoke the administrator role."""
        user = self.get_user_by_id(student_id)
        if user is None:
            return False, "User not found."
        if is_admin and user.is_administrator:
            return False, "This user is already an administrator."
        if not is_admin and not user.is_administrator:
            return False, "This user is already a regular user."
        try:
            if not is_admin:
                if actor_id and actor_id == user.student_id:
                    return False, "You cannot remove your own administrator role."
                admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                if admins <= 1:
                    return False, "At least one administrator must remain in the system."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, user.student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("change_permission", actor_id, f"user {user.student_id} set to {role}")
        return True, f"User '{user.student_id}' is now a {role}."

    def delete_user(self, student_id, actor_id=None):
        """Delete a user. Users with active loans cannot be deleted; reservations are released."""
        sid = (student_id or "").strip()
        if actor_id and actor_id == sid:
            return False, "You cannot delete the account you are currently logged into."
        try:
            with db_manager.transaction() as conn:
                if not query_in(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError(f"User '{sid}' was not found.")
                active = query_in(conn, "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,))[0]["cnt"]
                if active:
                    raise BusinessError("This user still has borrowed books. Ask them to return all books first.")
                reservations = query_in(
                    conn,
                    "SELECT RecordId, BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                )
                for reservation in reservations:
                    remove_reservation_in(conn, reservation["RecordId"], reservation["BookId"])
                update_in(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                update_in(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("delete_user", actor_id, f"user {sid} deleted")
        return True, f"User '{sid}' has been deleted."


user_service = UserService()
