"""User account management."""
from models.entities import User
from services.book_service import shift_queue_after, sync_book_inventory
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import clean, validator

USER_SELECT = (
    "SELECT StudentId AS studentId, Name AS name, Password AS password, "
    "IsAdmin AS isAdmin, tel, CreateTime AS createTime, UpdateTime AS updateTime FROM user"
)


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        sid = clean(student_id)
        name_clean = clean(name)
        tel_clean = clean(tel) or None
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name_clean)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_tel(tel_clean)
        if not ok:
            return False, msg
        try:
            if self.get_user_by_id(sid) is not None:
                return False, "This student ID is already registered."
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, name_clean, encryptor.md5_hash(password), tel_clean),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("REGISTER", sid, f"New user registered: {name_clean}")
        return True, f"Registration successful! Welcome, {name_clean}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(USER_SELECT + " WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query(USER_SELECT + " ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def count_users(self) -> int:
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        assignments, params, changed = [], [], []
        if name is not None and clean(name):
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(clean(name))
            changed.append("name")
        if tel is not None:
            tel_clean = clean(tel) or None
            ok, msg = validator.validate_tel(tel_clean)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(tel_clean)
            changed.append("contact")
        if password:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
            changed.append("password")
        if not assignments:
            return False, "No changes were provided."
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", tuple(params)
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("UPDATE_USER", sid, f"Updated fields: {', '.join(changed)}")
        return True, "User information updated successfully."

    def set_admin(self, student_id, is_admin, acting_user_id=None):
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        if acting_user_id is not None and clean(acting_user_id) == sid and not is_admin:
            return False, "You cannot remove your own administrator privilege."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ? WHERE StudentId = ?", (1 if is_admin else 0, sid)
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("SET_ROLE", acting_user_id, f"User {sid} set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id, acting_user_id=None):
        sid = clean(student_id)
        if not sid:
            return False, "Student ID cannot be empty."
        if acting_user_id is not None and clean(acting_user_id) == sid:
            return False, "You cannot delete the account you are logged in with."
        try:
            with db_manager.transaction() as conn:
                user = conn.execute("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)).fetchone()
                if user is None:
                    return False, "User not found."
                active = conn.execute(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
                ).fetchone()["c"]
                if active:
                    return False, (f"User has {active} active loan(s). "
                                   "Return the books before deleting this account.")
                queued = conn.execute(
                    "SELECT BookId, BookingState FROM user_book WHERE StudentId = ? AND BookingState > 0",
                    (sid,),
                ).fetchall()
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                for row in queued:
                    shift_queue_after(conn, row["BookId"], row["BookingState"])
                    sync_book_inventory(conn, row["BookId"])
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("DELETE_USER", acting_user_id, f"Deleted user {sid}")
        return True, f"User {sid} has been deleted."


user_service = UserService()
