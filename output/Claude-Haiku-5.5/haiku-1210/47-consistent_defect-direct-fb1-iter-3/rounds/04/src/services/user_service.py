"""User account management service (registration, queries, updates, permissions)."""

from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _actor():
    # Imported lazily to avoid a circular import with auth_service.
    from services.auth_service import auth_service

    return auth_service.actor_id()


class UserService:
    """Business operations on the user table."""

    def register_user(self, student_id, name, password, tel=None):
        sid = (student_id or "").strip()
        name = (name or "").strip()
        tel = (tel or "").strip() or None
        for ok, err in (
            validator.validate_student_id(sid),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ):
            if not ok:
                return False, err
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if exists is not None:
                    return False, "This student ID is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                    (sid, name, encryptor.md5_hash(password), tel),
                )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("register_user", sid, f"registered user '{name}'")
        return True, f"Registration successful. Welcome, {name}! Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime FROM user ORDER BY StudentId"
        )

    def count_users(self):
        return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]

    def update_user(self, student_id, name=None, password=None, tel=None):
        sid = (student_id or "").strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates = {}
        if name is not None:
            ok, err = validator.validate_name(name)
            if not ok:
                return False, err
            updates["Name"] = name.strip()
        if password is not None:
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            updates["Password"] = encryptor.md5_hash(password)
        if tel is not None:
            ok, err = validator.validate_contact(tel)
            if not ok:
                return False, err
            updates["tel"] = tel.strip() or None
        if not updates:
            return False, "No changes were provided."
        set_clause = ", ".join(f"{column} = ?" for column in updates)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (*updates.values(), sid),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("update_user", _actor(), f"updated user {sid}: {', '.join(updates)}")
        return True, f"User {sid} updated successfully."

    def set_admin_flag(self, student_id, is_admin):
        sid = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                row = conn.execute("SELECT IsAdmin FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if row is None:
                    return False, "User not found."
                if not is_admin and row["IsAdmin"] == 1:
                    admins = conn.execute("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1").fetchone()["c"]
                    if admins <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (1 if is_admin else 0, sid),
                )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("change_permission", _actor(), f"user {sid} set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = (student_id or "").strip()
        if sid == _actor():
            return False, "You cannot delete the account you are currently logged in with."
        try:
            with db_manager.transaction() as conn:
                exists = conn.execute("SELECT 1 FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if exists is None:
                    return False, "User not found."
                open_items = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND "
                    "(BorrowState = 1 OR (ReturnTime IS NULL AND BorrowState = 0))",
                    (sid,),
                ).fetchone()["c"]
                if open_items:
                    return False, "This user has active loans or reservations and cannot be deleted."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("delete_user", _actor(), f"deleted user {sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
