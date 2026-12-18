"""User management: registration, profile maintenance, permissions and deletion."""
from models.user import User
from services.auth_service import auth_service
from services.borrow_service import remove_reservation_in_tx
from services.common import clean, current_actor, guarded
from utils.database import db_manager, fetch_all, fetch_one
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    @guarded("optional")
    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (clean(student_id),))
        return User.from_row(rows[0]) if rows else None

    @guarded("list")
    def get_all_users(self):
        rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    @guarded("result")
    def register_user(self, student_id, name, password, tel=None):
        """Self-service registration of a regular user."""
        return self.add_user(student_id, name, password, tel=tel, is_admin=False)

    @guarded("result")
    def add_user(self, student_id, name, password, tel=None, is_admin=False):
        sid = clean(student_id)
        name_text = clean(name)
        tel_text = clean(tel)
        for ok, msg in (
            validator.validate_student_id(sid),
            validator.validate_name(name_text),
            validator.validate_password(password),
            validator.validate_tel(tel_text),
        ):
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} is already registered."
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, ?, ?)",
            (sid, name_text, encryptor.md5_hash(password), 1 if is_admin else 0, tel_text or None),
        )
        role = "administrator" if is_admin else "regular user"
        log_operation("user registration", current_actor(), f"created user {sid} as {role}")
        return True, f"Registration successful! Student ID: {sid}, name: {name_text}, role: {role}."

    @guarded("result")
    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None:
            ok, msg = validator.validate_name(clean(name))
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(clean(name))
            changed.append("name")
        if tel is not None:
            text = clean(tel)
            ok, msg = validator.validate_tel(text)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(text or None)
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
        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        db_manager.execute_update(f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?",
                                  tuple(params))
        if auth_service.current_user and auth_service.current_user.student_id == sid:
            auth_service.refresh_current_user()
        log_operation("user update", current_actor(), f"updated user {sid}: {', '.join(changed)}")
        return True, "User information updated successfully."

    @guarded("result")
    def set_admin_flag(self, student_id, is_admin):
        sid = clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        actor = auth_service.current_user
        if actor and actor.student_id == sid and not is_admin:
            return False, "You cannot remove your own administrator privilege."
        if user.is_administrator == bool(is_admin):
            return True, "The user already has this permission level."
        db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (1 if is_admin else 0, sid),
        )
        if actor and actor.student_id == sid:
            auth_service.refresh_current_user()
        log_operation("permission change", current_actor(), f"user {sid} administrator={bool(is_admin)}")
        return True, f"User {sid} is now {'an administrator' if is_admin else 'a regular user'}."

    @guarded("result")
    def delete_user(self, student_id):
        sid = clean(student_id)
        actor = auth_service.current_user
        if actor and actor.student_id == sid:
            return False, "You cannot delete the account you are logged into."

        def work(conn):
            if fetch_one(conn, "SELECT StudentId FROM user WHERE StudentId = ?", (sid,)) is None:
                return False, "User not found."
            active = fetch_one(conn, "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                               (sid,))["c"]
            if active:
                return False, f"The user still has {active} unreturned book(s); they must be returned first."
            reservations = fetch_all(
                conn,
                "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0 "
                "ORDER BY BookingState DESC",
                (sid,),
            )
            for item in reservations:
                remove_reservation_in_tx(conn, sid, item["BookId"], item["BookingState"])
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            return True, f"User {sid} has been deleted."

        ok, msg = db_manager.run_in_transaction(work)
        if ok:
            log_operation("user delete", current_actor(), f"deleted user {sid}")
        return ok, msg


user_service = UserService()
