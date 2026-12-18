"""User account management (registration, CRUD, roles)."""
from services.auth_service import auth_service
from utils.database import db_manager, DatabaseError, BusinessRuleError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


def _clean(value):
    return "" if value is None else str(value).strip()


def _operator():
    user = auth_service.current_user
    return user["StudentId"] if user else "system"


class UserService:
    USER_COLUMNS = "StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime"

    def register_user(self, student_id, name, password, tel=None):
        sid = _clean(student_id)
        uname = _clean(name)
        tel_value = _clean(tel)
        ok, msg = validator.validate_student_id(sid)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(uname)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        if tel_value:
            ok, msg = validator.validate_tel(tel_value)
            if not ok:
                return False, msg
        if self.get_user_by_id(sid) is not None:
            return False, f"Student ID '{sid}' is already registered."
        try:
            db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, CreateTime, UpdateTime) "
                "VALUES (?, ?, ?, 0, ?, datetime('now','localtime'), datetime('now','localtime'))",
                (sid, uname, encryptor.md5_hash(password), tel_value or None))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_REGISTER", _operator(), f"registered student_id={sid}")
        return True, f"Registration successful! Welcome, {uname}. Your student ID is {sid}."

    def get_user_by_id(self, student_id):
        sid = _clean(student_id)
        if not sid:
            return None
        try:
            rows = db_manager.execute_query(
                f"SELECT {self.USER_COLUMNS} FROM user WHERE StudentId = ?", (sid,))
        except DatabaseError:
            return None
        return rows[0] if rows else None

    def get_all_users(self):
        try:
            return db_manager.execute_query(
                f"SELECT {self.USER_COLUMNS} FROM user ORDER BY StudentId")
        except DatabaseError:
            return []

    def count_users(self):
        try:
            return db_manager.execute_query("SELECT COUNT(*) AS c FROM user")[0]["c"]
        except DatabaseError:
            return 0

    def count_admins(self):
        try:
            return db_manager.execute_query(
                "SELECT COUNT(*) AS c FROM user WHERE IsAdmin = 1")[0]["c"]
        except DatabaseError:
            return 0

    def update_user(self, student_id, name=None, tel=None, password=None):
        """Update fields. None means unchanged; an empty tel string clears the contact."""
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        updates = {}
        if name is not None:
            new_name = _clean(name)
            ok, msg = validator.validate_name(new_name)
            if not ok:
                return False, msg
            updates["Name"] = new_name
        if tel is not None:
            new_tel = _clean(tel)
            if new_tel:
                ok, msg = validator.validate_tel(new_tel)
                if not ok:
                    return False, msg
                updates["tel"] = new_tel
            else:
                updates["tel"] = None
        if password is not None:
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates["Password"] = encryptor.md5_hash(password)
        if not updates:
            return False, "No changes were provided."
        sets = [f"{column} = ?" for column in updates]
        params = list(updates.values())
        sets.append("UpdateTime = datetime('now','localtime')")
        params.append(sid)
        try:
            db_manager.execute_update(
                f"UPDATE user SET {', '.join(sets)} WHERE StudentId = ?", tuple(params))
        except DatabaseError as exc:
            return False, str(exc)
        log_operation("USER_UPDATE", _operator(), f"updated student_id={sid} fields={list(updates)}")
        return True, f"User '{sid}' updated successfully."

    def delete_user(self, student_id):
        sid = _clean(student_id)
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        current = auth_service.current_user
        if current and current["StudentId"] == sid:
            return False, "You cannot delete the account you are currently logged in with."

        def _work(conn):
            active = conn.execute(
                "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (sid,)).fetchone()["c"]
            if active:
                raise BusinessRuleError(
                    f"Cannot delete: the user still has {active} book(s) on loan. "
                    "Return them first.")
            conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            return True

        try:
            db_manager.run_in_transaction(_work)
        except (BusinessRuleError, DatabaseError) as exc:
            return False, str(exc)
        log_operation("USER_DELETE", _operator(), f"deleted student_id={sid}")
        return True, f"User '{sid}' deleted."

    def set_user_role(self, student_id, is_admin):
        """Grant (True/1) or revoke (False/0) administrator privileges."""
        sid = _clean(student_id)
        user = self.get_user_by_id(sid)
        if user is None:
            return False, "User not found."
        new_role = 1 if is_admin in (True, 1, "1") else 0
        if int(user["IsAdmin"] or 0) == new_role:
            label = "administrator" if new_role else "regular user"
            return False, f"User '{sid}' is already a {label}."
        if new_role == 0 and self.count_admins() <= 1:
            return False, "Cannot revoke the only administrator account."
        try:
            db_manager.execute_update(
                "UPDATE user SET IsAdmin = ?, UpdateTime = datetime('now','localtime') "
                "WHERE StudentId = ?", (new_role, sid))
        except DatabaseError as exc:
            return False, str(exc)
        label = "administrator" if new_role else "regular user"
        log_operation("ROLE_CHANGE", _operator(), f"student_id={sid} role={label}")
        return True, f"User '{sid}' is now a {label}."


user_service = UserService()
