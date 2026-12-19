"""User account management. Service methods do not check admin rights; menus do."""
from models.user import User
from utils.database import DatabaseError, db_manager, fetch_scalar
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator


class UserService:
    def get_user_by_id(self, student_id):
        if not student_id:
            return None
        try:
            rows = db_manager.execute_query(
                "SELECT * FROM user WHERE StudentId = ?", (str(student_id).strip(),)
            )
        except DatabaseError:
            return None
        return User.from_row(rows[0]) if rows else None

    def get_all_users(self):
        try:
            rows = db_manager.execute_query("SELECT * FROM user ORDER BY StudentId")
        except DatabaseError:
            return []
        return [User.from_row(row) for row in rows]

    def register_user(self, student_id, name, password, tel=None):
        student_id = (student_id or "").strip()
        name = (name or "").strip()
        tel_value = (tel or "").strip() or None

        ok, error = validator.validate_student_id(student_id)
        if not ok:
            return False, error
        ok, error = validator.validate_name(name)
        if not ok:
            return False, error
        ok, error = validator.validate_password(password)
        if not ok:
            return False, error
        ok, error = validator.validate_tel(tel_value)
        if not ok:
            return False, error

        try:
            with db_manager.transaction() as conn:
                exists = fetch_scalar(
                    conn, "SELECT COUNT(*) FROM user WHERE StudentId = ?", (student_id,)
                )
                if exists:
                    return False, f"Student ID '{student_id}' is already registered."
                conn.execute(
                    "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel, "
                    "CreateTime, UpdateTime) VALUES (?, ?, ?, 0, ?, "
                    "CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)",
                    (student_id, name, encryptor.md5_hash(password), tel_value),
                )
        except DatabaseError:
            return False, "Registration failed because of a database error. Please try again."

        log_operation("USER_REGISTER", student_id, f"name={name}")
        return True, f"Registration successful. Welcome, {name}! Your student ID is {student_id}."

    def update_user(self, student_id, name=None, tel=None):
        """None keeps a field; an empty string clears the contact field."""
        student_id = (student_id or "").strip()
        updates = {}
        if name is not None:
            ok, error = validator.validate_name(name)
            if not ok:
                return False, error
            updates["Name"] = name.strip()
        if tel is not None:
            ok, error = validator.validate_tel(tel)
            if not ok:
                return False, error
            updates["tel"] = tel.strip() or None
        if not updates:
            return False, "No changes were specified."
        try:
            with db_manager.transaction() as conn:
                if not fetch_scalar(conn, "SELECT COUNT(*) FROM user WHERE StudentId = ?", (student_id,)):
                    return False, f"No user with student ID '{student_id}'."
                set_clause = ", ".join(f"{column} = ?" for column in updates)
                conn.execute(
                    f"UPDATE user SET {set_clause}, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    list(updates.values()) + [student_id],
                )
        except DatabaseError:
            return False, "Update failed because of a database error."
        log_operation("USER_UPDATE", student_id, f"fields={list(updates)}")
        return True, f"User '{student_id}' updated successfully."

    def set_user_role(self, student_id, is_admin):
        student_id = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                rows = conn.execute(
                    "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)
                ).fetchall()
                if not rows:
                    return False, f"No user with student ID '{student_id}'."
                currently_admin = bool(rows[0][0])
                if currently_admin == bool(is_admin):
                    state = "an administrator" if is_admin else "a regular user"
                    return False, f"User '{student_id}' is already {state}."
                if currently_admin and not is_admin:
                    admin_count = fetch_scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
                    if admin_count <= 1:
                        return False, "At least one administrator must remain in the system."
                conn.execute(
                    "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP "
                    "WHERE StudentId = ?",
                    (1 if is_admin else 0, student_id),
                )
        except DatabaseError:
            return False, "Permission change failed because of a database error."
        role = "administrator" if is_admin else "regular user"
        log_operation("USER_ROLE", student_id, f"new role={role}")
        return True, f"User '{student_id}' is now a {role}."

    def delete_user(self, student_id):
        student_id = (student_id or "").strip()
        try:
            with db_manager.transaction() as conn:
                rows = conn.execute(
                    "SELECT IsAdmin FROM user WHERE StudentId = ?", (student_id,)
                ).fetchall()
                if not rows:
                    return False, f"No user with student ID '{student_id}'."
                if rows[0][0]:
                    admin_count = fetch_scalar(conn, "SELECT COUNT(*) FROM user WHERE IsAdmin = 1")
                    if admin_count <= 1:
                        return False, "The last administrator cannot be deleted."
                active = fetch_scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                    (student_id,),
                )
                if active:
                    return False, f"User has {active} book(s) on loan. Return them first."
                queued = fetch_scalar(
                    conn,
                    "SELECT COUNT(*) FROM user_book WHERE StudentId = ? AND BookingState > 0 "
                    "AND BorrowState = 0",
                    (student_id,),
                )
                if queued:
                    return False, "User has active reservations. Cancel them first."
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except DatabaseError:
            return False, "Deletion failed because of a database error."
        log_operation("USER_DELETE", student_id, "user removed with history")
        return True, f"User '{student_id}' deleted."


user_service = UserService()
