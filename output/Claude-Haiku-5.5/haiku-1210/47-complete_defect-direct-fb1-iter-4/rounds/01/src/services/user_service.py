"""User account management: registration, lookup, profile updates, roles and deletion."""

from config.settings import DEFAULT_ADMIN_ID, DEFAULT_ADMIN_PASSWORD
from utils.database import DatabaseError, db_manager
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


class UserService:
    """Operations on the ``user`` table. Permission checks are done by the menus."""

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(
                "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime "
                "FROM user ORDER BY StudentId"
            )
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user") or 0)
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return int(db_manager.scalar("SELECT COUNT(*) FROM user WHERE IsAdmin = 1") or 0)
        except DatabaseError:
            return 0

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        display_name = _clean(name)
        contact = _clean(tel)

        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(display_name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_contact(contact)
        if not ok:
            return False, msg

        if self.get_user_by_id(sid) is not None:
            return False, "This student ID is already registered."

        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, display_name, encryptor.md5_hash(password), contact or None),
            )
        except DatabaseError:
            return False, "Registration failed due to a database error."

        log_operation("REGISTER", sid, f"new account created for {display_name}")
        return True, f"Registration successful! Welcome, {display_name}. Your student ID is {sid}."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update profile fields. A value of None means 'leave unchanged'."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        assignments = []
        params = []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            assignments.append("Name = ?")
            params.append(_clean(name))
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            ok, msg = validator.validate_contact(tel)
            if not ok:
                return False, msg
            assignments.append("tel = ?")
            params.append(_clean(tel) or None)

        if not assignments:
            return False, "No changes were provided."

        assignments.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(assignments)} WHERE StudentId = ?", params
            )
        except DatabaseError:
            return False, "Update failed due to a database error."

        log_operation("USER_UPDATE", sid, "profile information updated")
        return True, f"User {sid} updated successfully."

    def change_password(self, student_id, old_password, new_password):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if user["Password"] != encryptor.md5_hash(old_password or ""):
            return False, "The current password is incorrect."
        ok, msg = self.update_user(sid, password=new_password)
        if ok:
            log_operation("PASSWORD_CHANGE", sid, "password changed")
            return True, "Password changed successfully."
        return ok, msg

    def set_user_role(self, student_id, is_admin):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        target = 1 if is_admin else 0
        if int(user["IsAdmin"] or 0) == target:
            return True, f"User {sid} already has this role."
        if target == 0 and self.count_admins() <= 1:
            return False, "Cannot remove the last administrator."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                (target, sid),
            )
        except DatabaseError:
            return False, "Role change failed due to a database error."
        role = "administrator" if target else "regular user"
        log_operation("ROLE_CHANGE", sid, f"role set to {role}")
        return True, f"User {sid} is now a {role}."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        if int(user["IsAdmin"] or 0) == 1 and self.count_admins() <= 1:
            return False, "Cannot delete the last administrator."
        try:
            with db_manager.transaction() as tx:
                active = int(tx.scalar(
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? "
                    "AND (BorrowState = 1 OR BookingState > 0)",
                    (sid,),
                ) or 0)
                if active:
                    return False, ("This user still has active loans or reservations. "
                                   "Return books and cancel reservations first.")
                tx.update("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                tx.update("DELETE FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return False, "Deletion failed due to a database error."
        log_operation("USER_DELETE", sid, "user account deleted")
        return True, f"User {sid} has been deleted."

    def ensure_default_admin(self):
        """Make sure at least one administrator exists (creates the default one if needed)."""
        try:
            if self.count_admins() > 0:
                return False, "An administrator account already exists."
            existing = self.get_user_by_id(DEFAULT_ADMIN_ID)
            if existing is not None:
                db_manager.execute_update(
                    "UPDATE user SET IsAdmin = 1, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
                    (DEFAULT_ADMIN_ID,),
                )
            else:
                db_manager.execute_update(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) "
                    "VALUES (?, ?, ?, 1, NULL)",
                    (DEFAULT_ADMIN_ID, "Administrator", encryptor.md5_hash(DEFAULT_ADMIN_PASSWORD)),
                )
        except DatabaseError:
            return False, "Could not create the default administrator account."
        log_operation("ADMIN_CREATED", DEFAULT_ADMIN_ID, "default administrator account ready")
        return True, (f"Default administrator: ID '{DEFAULT_ADMIN_ID}', password "
                      f"'{DEFAULT_ADMIN_PASSWORD}'. Please change the password after login.")


user_service = UserService()
