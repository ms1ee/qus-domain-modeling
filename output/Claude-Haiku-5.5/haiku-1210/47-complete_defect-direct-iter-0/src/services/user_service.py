"""User account management: registration, lookup, update, deletion and roles."""
from models.entities import User
from services.reservation_queue import drop_reservation
from utils.database import BusinessError, DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class UserService:
    def __init__(self):
        self.db = db_manager

    def register_user(self, student_id, name, password, tel=None):
        for ok, message in (
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_contact(tel),
        ):
            if not ok:
                return False, message
        sid = str(student_id).strip()
        uname = str(name).strip()
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID '{sid}' is already registered."
            self.db.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, uname, encryptor.md5_hash(password), _clean(tel)),
            )
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_REGISTER", sid, "new regular user registered")
        return True, f"Registration successful! Welcome, {uname} (Student ID: {sid})."

    def get_user_by_id(self, student_id):
        rows = self.db.execute_query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        rows = self.db.execute_query("SELECT * FROM user ORDER BY StudentId")
        return [User.from_row(row) for row in rows]

    def count_users(self):
        return int(self.db.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])

    def update_user(self, student_id, name=None, password=None, tel=None):
        for ok, message in (
            validator.validate_name(name) if name else (True, ""),
            validator.validate_password(password) if password else (True, ""),
            validator.validate_contact(tel) if tel else (True, ""),
        ):
            if not ok:
                return False, message
        try:
            with self.db.transaction() as tx:
                rows = tx.query("SELECT * FROM user WHERE StudentId = ?", (student_id,))
                if not rows:
                    raise BusinessError("User not found.")
                current = rows[0]
                new_name = str(name).strip() if name else current["Name"]
                new_hash = encryptor.md5_hash(password) if password else current["Password"]
                new_tel = str(tel).strip() if tel else current["tel"]
                tx.update(
                    "UPDATE user SET Name = ?, Password = ?, tel = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (new_name, new_hash, new_tel, student_id),
                )
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", student_id, "profile updated")
        return True, "User information updated successfully."

    def delete_user(self, student_id):
        sid = (student_id or "").strip()
        try:
            with self.db.transaction() as tx:
                if not tx.query("SELECT StudentId FROM user WHERE StudentId = ?", (sid,)):
                    raise BusinessError("User not found.")
                active = int(tx.query(
                    "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (sid,))[0]["c"])
                if active:
                    raise BusinessError(
                        f"This user still has {active} borrowed book(s). They must return them first.")
                reservations = tx.query(
                    "SELECT RecordId, BookId, BookingState FROM user_book "
                    "WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,))
                for row in reservations:
                    drop_reservation(tx, row["RecordId"], row["BookId"], row["BookingState"])
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except (BusinessError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", sid, "user account and records deleted")
        return True, f"User {sid} and their circulation records were deleted."

    def set_user_role(self, student_id, is_admin):
        try:
            if self.get_user_by_id(student_id) is None:
                return False, "User not found."
            self.db.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (1 if is_admin else 0, student_id),
            )
        except DatabaseError as exc:
            return False, str(exc)
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", student_id, f"role set to {role}")
        return True, f"User {student_id} is now a {role}."


user_service = UserService()
