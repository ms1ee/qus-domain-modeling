"""User account service: registration, CRUD, roles and the default administrator."""

import sqlite3

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from services.reservation_queue import remove_reservation_in_tx
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.errors import BusinessError, DatabaseError, safe_result
from utils.logger import log_error, log_operation, log_system_event
from utils.validators import validator

_DB_ERRORS = (DatabaseError, sqlite3.Error)


class UserService:
    """Business operations on the user table."""

    # ----- queries -----
    def get_user_by_id(self, student_id):
        sid = validator.clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except _DB_ERRORS:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except _DB_ERRORS:
            return []

    def count_users(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user")
            return int(rows[0]["total"] or 0)
        except _DB_ERRORS:
            return 0

    def count_admins(self):
        try:
            rows = db_manager.execute_query("SELECT COUNT(*) AS total FROM user WHERE IsAdmin = 1")
            return int(rows[0]["total"] or 0)
        except _DB_ERRORS:
            return 0

    def _exists(self, sid):
        return bool(db_manager.execute_query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)))

    def _require_user(self, sid):
        user = self.get_user_by_id(sid)
        if user is None:
            raise BusinessError("User not found.")
        return user

    # ----- internal creation -----
    def _create(self, student_id, name, password, tel, is_admin, actor_id):
        sid = validator.clean(student_id)
        nm = validator.clean(name)
        pw = "" if password is None else str(password)
        tl = validator.clean(tel)
        checks = (
            validator.validate_student_id(sid),
            validator.validate_name(nm),
            validator.validate_password(pw),
            validator.validate_tel(tl, required=False),
        )
        for ok, msg in checks:
            if not ok:
                raise BusinessError(msg)
        if self._exists(sid):
            raise BusinessError(f"Student ID {sid} is already registered.")
        flag = 1 if is_admin else 0
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, nm, encryptor.md5_hash(pw), flag, tl or None),
        )
        log_operation("USER_CREATE", actor_id, f"created user {sid} admin={flag}")
        return sid

    # ----- public operations -----
    @safe_result
    def register_user(self, student_id, name, password, tel=None):
        sid = self._create(student_id, name, password, tel, False, actor_id=validator.clean(student_id))
        return f"Registration successful. Student ID {sid} is now registered; please log in."

    @safe_result
    def admin_create_user(self, student_id, name, password, tel=None, is_admin=False, actor_id="system"):
        sid = self._create(student_id, name, password, tel, bool(is_admin), actor_id=actor_id)
        role = "administrator" if is_admin else "regular user"
        return f"User {sid} created as {role}."

    @safe_result
    def update_user(self, student_id, name=None, password=None, tel=None, actor_id="system"):
        sid = validator.clean(student_id)
        self._require_user(sid)
        assignments, params, changed = [], [], []
        if name is not None:
            nm = validator.clean(name)
            ok, msg = validator.validate_name(nm)
            if not ok:
                raise BusinessError(msg)
            assignments.append("Name = ?")
            params.append(nm)
            changed.append("name")
        if password is not None:
            pw = str(password)
            ok, msg = validator.validate_password(pw)
            if not ok:
                raise BusinessError(msg)
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(pw))
            changed.append("password")
        if tel is not None:
            tl = validator.clean(tel)
            if tl:
                ok, msg = validator.validate_tel(tl, required=False)
                if not ok:
                    raise BusinessError(msg)
            assignments.append("tel = ?")
            params.append(tl or None)
            changed.append("contact")
        if not assignments:
            raise BusinessError("No changes were provided.")
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
            tuple(params),
        )
        log_operation("USER_UPDATE", actor_id, f"updated {sid}: {', '.join(changed)}")
        return f"User {sid} updated successfully ({', '.join(changed)})."

    @safe_result
    def set_user_role(self, student_id, is_admin, actor_id="system"):
        sid = validator.clean(student_id)
        user = self._require_user(sid)
        flag = 1 if is_admin else 0
        if flag == 0 and sid == actor_id:
            raise BusinessError("You cannot remove your own administrator rights.")
        if flag == 0 and int(user.get("IsAdmin") or 0) == 1 and self.count_admins() <= 1:
            raise BusinessError("At least one administrator must remain in the system.")
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (flag, sid),
        )
        log_operation("ROLE_CHANGE", actor_id, f"user {sid} admin={flag}")
        return f"User {sid} is now {'an administrator' if flag else 'a regular user'}."

    @safe_result
    def delete_user(self, student_id, actor_id="system"):
        sid = validator.clean(student_id)
        with db_manager.transaction() as tx:
            rows = tx.query("SELECT * FROM user WHERE StudentId = ?", (sid,))
            if not rows:
                raise BusinessError("User not found.")
            user = rows[0]
            if sid == actor_id:
                raise BusinessError("You cannot delete the account you are logged in with.")
            if int(user["IsAdmin"] or 0) == 1:
                admins = tx.query_one("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")["c"]
                if admins <= 1:
                    raise BusinessError("Cannot delete the last administrator.")
            active = tx.query_one(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,),
            )["c"]
            if active:
                raise BusinessError(
                    f"User still has {active} book(s) on loan. Ask the user to return them first."
                )
            queued = tx.query("SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0", (sid,))
            for item in queued:
                remove_reservation_in_tx(tx, sid, item["BookId"])
            tx.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            tx.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("USER_DELETE", actor_id, f"deleted user {sid}")
        return f"User {sid} has been deleted."

    def ensure_default_admin(self):
        """Create (or promote) the default administrator if no administrator exists."""
        try:
            if self.count_admins() > 0:
                return False
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            if existing is not None:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
            log_system_event("ADMIN_BOOTSTRAP", f"default administrator '{DEFAULT_ADMIN_ID}' ready")
            return True
        except _DB_ERRORS as exc:
            log_error("admin.bootstrap", str(exc))
            return False


user_service = UserService()
