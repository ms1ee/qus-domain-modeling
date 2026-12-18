"""User account services: creation, lookup, maintenance, roles and deletion."""
from utils.database import BusinessRuleError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


def _operator():
    """Return the logged-in student ID for logging (imported lazily to avoid cycles)."""
    from services.auth_service import auth_service
    return auth_service.current_operator()


class UserService:
    """CRUD and permission operations on user accounts."""

    @staticmethod
    def sanitize(row):
        """Return a copy of a user row without the password hash."""
        if row is None:
            return None
        data = dict(row)
        data.pop("Password", None)
        data["IsAdmin"] = int(data.get("IsAdmin") or 0)
        return data

    @staticmethod
    def _norm_id(value):
        return "" if value is None else str(value).strip()

    def get_user_row(self, student_id):
        """Return the raw user row including the password hash (internal use)."""
        rows = db_manager.execute_query(
            "SELECT * FROM user WHERE StudentId = ?", (self._norm_id(student_id),))
        return rows[0] if rows else None

    def get_user_by_id(self, student_id):
        """Return the user dict (without password) or None."""
        try:
            return self.sanitize(self.get_user_row(student_id))
        except DatabaseError:
            return None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query(f"SELECT {USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [self.sanitize(row) for row in rows]

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"]
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
        except DatabaseError:
            return 0

    def _validate_profile(self, student_id, name, password, tel, need_password=True):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return msg
        if need_password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return msg
        ok, msg = validator.validate_tel(tel)
        if not ok:
            return msg
        return ""

    def create_user(self, student_id, name, password, tel=None, is_admin=False):
        """Create an account. Returns (success, message)."""
        sid = self._norm_id(student_id)
        name = "" if name is None else str(name).strip()
        tel_text = "" if tel is None else str(tel).strip()
        error = self._validate_profile(sid, name, password, tel_text)
        if error:
            return False, error
        try:
            with db_manager.transaction() as tx:
                if tx.query("SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError("This student ID is already registered.")
                tx.update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                    "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (sid, name, encryptor.md5_hash(password), 1 if is_admin else 0, tel_text or None),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_CREATE", _operator(), f"created {role} {sid}")
        return True, f"User {sid} ({name}) created successfully as {role}."

    def register_user(self, student_id, name, password, tel=None):
        """Self-registration of a regular user. Returns (success, message)."""
        ok, message = self.create_user(student_id, name, password, tel, is_admin=False)
        if ok:
            log_operation("REGISTER", str(student_id).strip(), "self registration completed")
            return True, (f"Registration successful! Welcome, {str(name).strip()}. "
                          f"You can now log in with student ID {str(student_id).strip()}.")
        return False, message

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update profile fields; None means unchanged. Returns (success, message)."""
        sid = self._norm_id(student_id)
        assignments, params, changed = [], [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(str(name).strip())
            changed.append("name")
        if tel is not None:
            ok, msg = validator.validate_tel(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(str(tel).strip() or None)
            changed.append("contact")
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were provided."
        try:
            with db_manager.transaction() as tx:
                if not tx.query("SELECT 1 AS x FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessRuleError("User not found.")
                tx.update(
                    f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    tuple(params) + (sid,),
                )
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", _operator(), f"updated user {sid}: {', '.join(changed)}")
        return True, f"User {sid} updated successfully."

    def change_password(self, student_id, old_password, new_password):
        """Change a password after verifying the old one. Returns (success, message)."""
        row = self.get_user_row(student_id) if student_id else None
        if row is None:
            return False, "User not found."
        if row["Password"] != encryptor.md5_hash(old_password):
            return False, "Current password is incorrect."
        ok, msg = validator.validate_password(new_password)
        if not ok:
            return False, msg
        return self.update_user(student_id, password=new_password)

    def set_user_role(self, student_id, is_admin):
        """Grant or revoke administrator rights. Returns (success, message)."""
        sid = self._norm_id(student_id)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                currently_admin = int(rows[0]["IsAdmin"] or 0) == 1
                if not is_admin and currently_admin:
                    count = tx.query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if count <= 1:
                        raise BusinessRuleError("Cannot remove administrator rights from the last administrator.")
                tx.update("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                          (1 if is_admin else 0, sid))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", _operator(), f"set role of {sid} to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        """Delete an account with no active loans or reservations. Returns (success, message)."""
        sid = self._norm_id(student_id)
        try:
            with db_manager.transaction() as tx:
                rows = tx.query("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    raise BusinessRuleError("User not found.")
                active = tx.query(
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)", (sid,))[0]["cnt"]
                if active:
                    raise BusinessRuleError("This user still has active loans or reservations and cannot be deleted.")
                if int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = tx.query("SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"]
                    if admins <= 1:
                        raise BusinessRuleError("Cannot delete the last administrator account.")
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", _operator(), f"deleted user {sid}")
        return True, f"User {sid} deleted successfully."


user_service = UserService()
