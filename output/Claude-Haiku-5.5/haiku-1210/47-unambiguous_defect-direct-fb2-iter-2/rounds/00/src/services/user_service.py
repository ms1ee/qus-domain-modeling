"""User account service: registration, lookup and administration."""
from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, DEFAULT_ADMIN_PASSWORD
from services.auth_service import auth_service
from services.borrow_service import remove_reservation_on
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation, log_system_event
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _public(row):
    """Copy of a user row without the password hash."""
    if row is None:
        return None
    data = dict(row)
    data.pop("Password", None)
    return data


class UserService:
    """Account operations. Permission checks are performed by the menus."""

    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        sid = _clean(student_id)
        uname = _clean(name)
        tel_text = _clean(tel)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(uname)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel_text)
        if not ok:
            return False, msg
        try:
            with db_manager.transaction() as conn:
                if db_manager.query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"Student ID '{sid}' is already registered."
                db_manager.update_on(
                    conn,
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, uname, encryptor.md5_hash(password), tel_text or None),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_REGISTER", sid, "account created")
        return True, f"Registration successful! Student ID: {sid}, Name: {uname}. You can now log in."

    def get_user_by_id(self, student_id):
        """Return the user (without password) or None."""
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (_clean(student_id),)
            )
        except DatabaseError:
            return None
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        """All users (without passwords), ordered by student ID."""
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [_public(r) for r in rows]

    def get_user_count(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS cnt FROM user")[0]["cnt"])
        except (DatabaseError, IndexError, KeyError):
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update name, password and/or contact. None or '' keeps the current value."""
        sid = _clean(student_id)
        updates = {}
        if _clean(name):
            ok, msg = validator.validate_name(_clean(name))
            if not ok:
                return False, msg
            updates["Name"] = _clean(name)
        if password is not None and str(password) != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates["Password"] = encryptor.md5_hash(password)
        if _clean(tel):
            ok, msg = validator.validate_tel(_clean(tel))
            if not ok:
                return False, msg
            updates["tel"] = _clean(tel)
        if not updates:
            return False, "No changes were entered."
        try:
            with db_manager.transaction() as conn:
                if not db_manager.query_on(conn, "SELECT 1 FROM user WHERE StudentId = ?", (sid,)):
                    return False, f"User '{sid}' was not found."
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                db_manager.update_on(
                    conn,
                    f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    tuple(updates.values()) + (sid,),
                )
                refreshed = db_manager.query_on(
                    conn, "SELECT Name, tel FROM user WHERE StudentId = ?", (sid,)
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", _actor(), f"user={sid} fields={','.join(updates.keys())}")
        info = refreshed[0] if refreshed else {}
        return True, f"User '{sid}' updated successfully (name: {info.get('Name')}, contact: {info.get('tel') or '-'})."

    def set_admin_role(self, student_id, is_admin):
        """Grant (True) or revoke (False) the administrator role."""
        sid = _clean(student_id)
        flag = 1 if is_admin else 0
        current = auth_service.current_user
        if current and current["StudentId"] == sid and flag == 0:
            return False, "You cannot remove your own administrator role."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(conn, "SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,))
                if not rows:
                    return False, f"User '{sid}' was not found."
                if int(rows[0]["IsAdmin"] or 0) == flag:
                    return True, f"No change: user '{sid}' already has that role."
                if flag == 0:
                    admins = int(db_manager.query_on(
                        conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"])
                    if admins <= 1:
                        return False, "At least one administrator must remain in the system."
                db_manager.update_on(
                    conn,
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (flag, sid),
                )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if flag else "regular user"
        log_operation("USER_ROLE", _actor(), f"user={sid} role={role}")
        return True, f"User '{sid}' is now a {role}."

    def delete_user(self, student_id):
        """Delete an account after checking loans. Returns (success, message)."""
        sid = _clean(student_id)
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                rows = db_manager.query_on(
                    conn, "SELECT StudentId, Name, IsAdmin FROM user WHERE StudentId = ?", (sid,)
                )
                if not rows:
                    return False, f"User '{sid}' was not found."
                loans = int(db_manager.query_on(
                    conn,
                    "SELECT COUNT(*) AS cnt FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,),
                )[0]["cnt"])
                if loans:
                    return False, (f"Cannot delete: the user still has {loans} book(s) on loan. "
                                   "Return them first.")
                if int(rows[0]["IsAdmin"] or 0) == 1:
                    admins = int(db_manager.query_on(
                        conn, "SELECT COUNT(*) AS cnt FROM user WHERE IsAdmin = 1")[0]["cnt"])
                    if admins <= 1:
                        return False, "Cannot delete the last administrator account."
                reservations = db_manager.query_on(
                    conn,
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                )
                for row in reservations:
                    remove_reservation_on(conn, sid, row["BookId"])
                db_manager.update_on(conn, "DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.update_on(conn, "DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_DELETE", _actor(), f"user={sid}")
        return True, f"User '{sid}' and their circulation history were deleted."

    def ensure_default_admin(self):
        """Create the default administrator if no administrator exists."""
        try:
            if db_manager.execute_query("SELECT 1 AS found FROM user WHERE IsAdmin = 1 LIMIT 1"):
                return False
            with db_manager.transaction() as conn:
                db_manager.update_on(
                    conn,
                    "INSERT OR IGNORE INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, DEFAULT_ADMIN_NAME, encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
                db_manager.update_on(
                    conn, "UPDATE user SET IsAdmin = 1 WHERE StudentId = ?", (DEFAULT_ADMIN_ID,)
                )
        except DatabaseError:
            return False
        log_system_event(
            "DEFAULT_ADMIN",
            f"created default administrator '{DEFAULT_ADMIN_ID}'; change its password after first login",
        )
        return True


def _actor():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


user_service = UserService()
