"""User account management: creation, lookup, update, roles and deletion."""

from models.entities import user_from_row
from services.common import ServiceRejected, clean, current_operator, like_pattern
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator

DB_FAILURE = "The operation failed because of a database error. Please try again."


class UserService:
    def create_user(self, student_id, name, password, tel=None, is_admin=0):
        """Validate and insert a user. Passwords are stored as MD5 hashes."""
        sid = clean(student_id)
        uname = clean(name)
        contact = clean(tel) or None
        ok, err = validator.validate_student_id(sid)
        if not ok:
            return False, err
        ok, err = validator.validate_name(uname)
        if not ok:
            return False, err
        ok, err = validator.validate_password(password)
        if not ok:
            return False, err
        if contact is not None:
            ok, err = validator.validate_tel(contact)
            if not ok:
                return False, err
        if is_admin not in (0, 1):
            return False, "Administrator flag must be 0 (regular user) or 1 (administrator)."
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID {sid} already exists."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                (sid, uname, encryptor.md5_hash(password), is_admin, contact),
            )
        except DatabaseError:
            return False, DB_FAILURE
        role = "administrator" if is_admin else "regular user"
        log_operation("create_user", current_operator() or sid, f"Created {role} {sid}")
        return True, f"User {uname} ({sid}) created successfully."

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = self.create_user(student_id, name, password, tel, 0)
        if ok:
            return True, f"Registration successful! Your student ID is {clean(student_id)}. You can now log in."
        return False, msg

    def get_user_by_id(self, student_id):
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (clean(student_id),))
        except DatabaseError:
            return None
        return user_from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [user_from_row(row) for row in rows]

    def search_users_by_name(self, keyword):
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE Name LIKE ? ESCAPE '!' ORDER BY StudentId",
                (like_pattern(clean(keyword)),),
            )
        except DatabaseError:
            return []
        return [user_from_row(row) for row in rows]

    def count_users(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"])
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return int(db_manager.execute_query("SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"])
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None means 'keep the current value'."""
        sid = clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        changes = []
        if name is not None:
            uname = clean(name)
            ok, err = validator.validate_name(uname)
            if not ok:
                return False, err
            changes.append(("Name", uname))
        if password is not None and password != "":
            ok, err = validator.validate_password(password)
            if not ok:
                return False, err
            changes.append(("Password", encryptor.md5_hash(password)))
        if tel is not None:
            contact = clean(tel)
            if contact:
                ok, err = validator.validate_tel(contact)
                if not ok:
                    return False, err
            changes.append(("tel", contact or None))
        if not changes:
            return False, "No changes were provided."
        assignments = ", ".join(f"{column} = ?" for column, _ in changes)
        values = [value for _, value in changes]
        try:
            db_manager.execute_update(
                f"UPDATE user SET {assignments}, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (*values, sid),
            )
        except DatabaseError:
            return False, DB_FAILURE
        fields = ", ".join(column for column, _ in changes)
        log_operation("update_user", current_operator(), f"Updated user {sid} fields: {fields}")
        return True, f"User {sid} updated successfully."

    def set_user_role(self, student_id, is_admin):
        sid = clean(student_id)
        flag = 1 if is_admin else 0
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        if target.is_admin == flag:
            return False, f"User {sid} already has that role."
        if flag == 0 and self.count_admins() <= 1:
            return False, "Cannot demote the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (flag, sid),
            )
        except DatabaseError:
            return False, DB_FAILURE
        role = "an administrator" if flag else "a regular user"
        log_operation("change_role", current_operator(), f"User {sid} is now {role}")
        return True, f"User {sid} is now {role}."

    def delete_user(self, student_id):
        """Delete a user. Users with active loans or reservations cannot be deleted."""
        sid = clean(student_id)
        target = self.get_user_by_id(sid)
        if target is None:
            return False, "User not found."
        if sid == current_operator():
            return False, "You cannot delete the account you are logged in with."
        if target.is_admin == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with db_manager.transaction():
                rows = db_manager.execute_query(
                    "SELECT COUNT(*) AS c FROM user_book "
                    "WHERE StudentId = ? AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                )
                if int(rows[0]["c"]) > 0:
                    raise ServiceRejected("This user has active loans or reservations and cannot be deleted.")
                db_manager.execute_update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except ServiceRejected as exc:
            return False, str(exc)
        except DatabaseError:
            return False, DB_FAILURE
        log_operation("delete_user", current_operator(), f"Deleted user {sid}")
        return True, f"User {sid} deleted."


user_service = UserService()
