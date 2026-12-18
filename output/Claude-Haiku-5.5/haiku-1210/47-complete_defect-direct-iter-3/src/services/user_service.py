"""User account management: registration, profile maintenance, roles and deletion."""
from services.auth_service import auth_service
from services.circulation_helpers import active_loan_count, remove_reservation
from utils.database import DatabaseError, TransactionAbort, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Business operations on the user table. Passwords are stored as MD5 hashes."""

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        name_text = _clean(name)
        tel_text = _clean(tel)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        ok, message = validator.validate_name(name_text)
        if not ok:
            return False, message
        ok, message = validator.validate_password(password)
        if not ok:
            return False, message
        ok, message = validator.validate_contact(tel_text)
        if not ok:
            return False, message
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID {sid} is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_text, encryptor.md5_hash(password), tel_text or None),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, "new regular user")
        return True, f"Registration successful! Welcome, {name_text} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(f"SELECT {PUBLIC_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def get_user_count(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")
            return int(rows[0]["cnt"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = _clean(student_id)
        assignments, params = [], []
        if name is not None:
            ok, message = validator.validate_name(name)
            if not ok:
                return False, message
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None and password != "":
            ok, message = validator.validate_password(password)
            if not ok:
                return False, message
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel_text = _clean(tel)
            ok, message = validator.validate_contact(tel_text)
            if not ok:
                return False, message
            assignments.append("tel = ?")
            params.append(tel_text or None)
        if not assignments:
            return False, "No changes were provided."
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", auth_service.actor_id(), f"user={sid}")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        ok, message = validator.validate_student_id(sid)
        if not ok:
            return False, message
        try:
            with db_manager.transaction() as conn:
                if conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone() is None:
                    raise TransactionAbort("User not found.")
                if active_loan_count(conn, sid) > 0:
                    raise TransactionAbort("This user still has books on loan. They must return them first.")
                book_ids = {
                    row["BookId"]
                    for row in conn.execute(
                        "SELECT DISTINCT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,)
                    ).fetchall()
                }
                for book_id in book_ids:
                    remove_reservation(conn, sid, book_id)
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except (TransactionAbort, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", auth_service.actor_id(), f"user={sid}; history removed")
        return True, f"User {sid} and their circulation history were deleted."

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return True, "The user already has this role. No change made."
        try:
            if target == 0:
                admins = db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")
                if int(admins[0]["cnt"]) <= 1:
                    return False, "Cannot remove administrator rights from the last administrator."
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?", (target, sid)
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if target else "regular user"
        log_operation("ROLE_CHANGE", auth_service.actor_id(), f"user={sid} role={role}")
        return True, f"User {sid} is now a {role}."


user_service = UserService()
