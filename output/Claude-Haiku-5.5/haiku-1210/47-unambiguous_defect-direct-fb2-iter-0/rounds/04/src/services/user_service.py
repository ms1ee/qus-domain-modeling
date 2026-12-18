"""User account management service."""
from services.reservation_queue import release_reservation
from utils.database import DatabaseError, RuleViolation, db_manager, safe_operation
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean_text, validator

USER_PUBLIC_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"


class UserService:
    @safe_operation()
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (bool success, str message)."""
        sid = clean_text(student_id)
        name_v = clean_text(name)
        tel_v = clean_text(tel)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_v),
            validator.validate_password(password),
            validator.validate_tel(tel_v),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
            (sid, name_v, encryptor.md5_hash(password), tel_v or None),
        )
        log_operation("register_user", sid, f"name={name_v}")
        return True, f"User '{name_v}' registered successfully (Student ID: {sid})."

    @safe_operation(mode="none")
    def get_user_by_id(self, student_id):
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    @safe_operation(mode="none")
    def get_user_with_password(self, student_id):
        """Internal use only: returns the record including the hashed password."""
        sid = clean_text(student_id)
        if not sid:
            return None
        rows = db_manager.execute_query(
            "SELECT StudentId, Name, Password, IsAdmin, tel FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    @safe_operation(mode="list")
    def get_all_users(self):
        return db_manager.execute_query(
            f"SELECT {USER_PUBLIC_COLUMNS} FROM user ORDER BY StudentId")

    @safe_operation()
    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update name, contact and/or password. None means 'leave unchanged'."""
        sid = clean_text(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            new_name = clean_text(name)
            ok, msg = validator.validate_name(new_name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(new_name)
            changed.append("name")
        if tel is not None:
            new_tel = clean_text(tel)
            ok, msg = validator.validate_tel(new_tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(new_tel or None)
            changed.append("contact")
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were specified."
        params.append(sid)
        db_manager.execute_update(
            f"UPDATE user SET {', '.join(assignments)}, UpdateTime = CURRENT_TIMESTAMP "
            "WHERE StudentId = ?",
            tuple(params),
        )
        log_operation("update_user", sid, "updated " + ", ".join(changed))
        return True, f"User {sid} updated successfully ({', '.join(changed)})."

    @safe_operation()
    def set_user_role(self, student_id, is_admin, acting_student_id=None):
        """Grant or revoke administrator rights."""
        sid = clean_text(student_id)
        acting = clean_text(acting_student_id) if acting_student_id else None
        if acting is not None and acting == sid:
            return False, "You cannot change your own role."
        new_flag = 1 if is_admin else 0
        with db_manager.transaction() as conn:
            target = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                                  (sid,)).fetchone()
            if target is None:
                raise RuleViolation("User not found.")
            if int(target["IsAdmin"] or 0) == new_flag:
                role_name = "administrator" if new_flag else "regular user"
                return True, f"User {sid} already has the {role_name} role."
            if new_flag == 0:
                admins = conn.execute("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1").fetchone()["n"]
                if admins <= 1:
                    raise RuleViolation("At least one administrator must remain in the system.")
            conn.execute("UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                         (new_flag, sid))
        role_name = "administrator" if new_flag else "regular user"
        log_operation("set_user_role", acting, f"target={sid} role={role_name}")
        return True, f"User {sid} is now a {role_name}."

    @safe_operation()
    def delete_user(self, student_id, acting_student_id=None):
        """Delete a user together with their loan history and reservations."""
        sid = clean_text(student_id)
        acting = clean_text(acting_student_id) if acting_student_id else None
        if acting is not None and acting == sid:
            return False, "You cannot delete the account you are logged in with."
        with db_manager.transaction() as conn:
            target = conn.execute("SELECT StudentId, IsAdmin FROM user WHERE StudentId = ?",
                                  (sid,)).fetchone()
            if target is None:
                raise RuleViolation("User not found.")
            if int(target["IsAdmin"] or 0) == 1:
                admins = conn.execute("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1").fetchone()["n"]
                if admins <= 1:
                    raise RuleViolation("Cannot delete the last administrator.")
            active = conn.execute(
                "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,)).fetchone()["n"]
            if active:
                raise RuleViolation(f"User still has {active} book(s) not returned. Process the returns first.")
            reservations = conn.execute(
                "SELECT BookId FROM user_book WHERE StudentId = ? AND BookingState > 0",
                (sid,)).fetchall()
            for row in reservations:
                release_reservation(conn, sid, row["BookId"])
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        log_operation("delete_user", acting, f"deleted={sid}")
        return True, f"User {sid} and associated records were deleted."

    @safe_operation(mode="none")
    def count_users(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user")
        return int(rows[0]["n"]) if rows else 0

    @safe_operation(mode="none")
    def count_admins(self):
        rows = db_manager.execute_query("SELECT COUNT(*) AS n FROM user WHERE IsAdmin = 1")
        return int(rows[0]["n"]) if rows else 0


user_service = UserService()
