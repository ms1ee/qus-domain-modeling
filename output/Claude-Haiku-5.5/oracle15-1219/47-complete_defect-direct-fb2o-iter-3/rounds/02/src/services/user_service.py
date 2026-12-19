"""User account management: registration, queries, updates and deletion."""
from utils.database import db_manager
from utils.encrypt import encryptor
from utils.logger import log_error, log_operation
from utils.validators import validator


class UserService:
    """Business logic for the user table. Permission checks happen in the menus."""

    def get_user_by_id(self, student_id):
        if student_id is None:
            return None
        sid = str(student_id).strip()
        if not sid:
            return None
        rows = db_manager.execute_query("SELECT * FROM user WHERE StudentId = ?", (sid,))
        return rows[0] if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            "SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime "
            "FROM user ORDER BY StudentId"
        )

    def register_user(self, student_id, name, password, tel=None):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        ok, msg = validator.validate_name(name)
        if not ok:
            return False, msg
        ok, msg = validator.validate_password(password)
        if not ok:
            return False, msg
        ok, msg = validator.validate_contact(tel)
        if not ok:
            return False, msg

        sid = student_id.strip()
        clean_name = name.strip()
        tel_value = (tel or "").strip() or None
        try:
            if self.get_user_by_id(sid) is not None:
                return False, f"Student ID {sid} is already registered."
            saved = db_manager.execute_update(
                "INSERT INTO user (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)",
                (sid, clean_name, encryptor.md5_hash(password), tel_value),
            )
            if not saved:
                return False, "Could not save the user. Please try again."
            log_operation("user_register", sid, f"name={clean_name}")
            return True, f"Registration successful! Welcome, {clean_name} (Student ID: {sid})."
        except Exception as exc:
            log_error("user_register", str(exc))
            return False, "Registration failed due to a system error."

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update selected fields. None keeps a field; an empty tel clears it."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        updates, params = [], []
        if name is not None:
            ok, msg = validator.validate_name(name)
            if not ok:
                return False, msg
            updates.append("Name = ?")
            params.append(name.strip())
        if password is not None and password != "":
            ok, msg = validator.validate_password(password)
            if not ok:
                return False, msg
            updates.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            if tel.strip() == "":
                updates.append("tel = NULL")
            else:
                ok, msg = validator.validate_contact(tel)
                if not ok:
                    return False, msg
                updates.append("tel = ?")
                params.append(tel.strip())
        if not updates:
            return False, "No changes were provided."

        updates.append("UpdateTime = CURRENT_TIMESTAMP")
        params.append(sid)
        sql = f"UPDATE user SET {', '.join(updates)} WHERE StudentId = ?"
        if db_manager.execute_update(sql, params):
            log_operation("user_update", sid, "fields updated")
            return True, f"User {sid} updated successfully."
        return False, "Update failed. Please try again."

    def set_user_role(self, student_id, is_admin):
        """Set privilege level: 1 = administrator, 0 = regular user."""
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."
        flag = 1 if is_admin else 0
        if db_manager.execute_update(
            "UPDATE user SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?",
            (flag, sid),
        ):
            role = "administrator" if flag else "regular user"
            log_operation("user_role", sid, f"role={role}")
            return True, f"User {sid} is now a {role}."
        return False, "Could not change the role. Please try again."

    def delete_user(self, student_id):
        ok, msg = validator.validate_student_id(student_id)
        if not ok:
            return False, msg
        sid = student_id.strip()
        if self.get_user_by_id(sid) is None:
            return False, "User not found."

        loans = db_manager.execute_query(
            "SELECT COUNT(*) AS c FROM user_book WHERE StudentId = ? AND BorrowState = 1", (sid,)
        )
        if loans and int(loans[0]["c"]) > 0:
            return False, "Cannot delete: the user still has borrowed books. Ask them to return all books first."
        try:
            with db_manager.transaction() as conn:
                pending = conn.execute(
                    "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                    (sid,),
                ).fetchall()
                for row in pending:
                    conn.execute(
                        "UPDATE book SET NumBookinged = NumBookinged - 1 "
                        "WHERE BookId = ? AND NumBookinged > 0",
                        (row["BookId"],),
                    )
                conn.execute("DELETE FROM user_book WHERE StudentId = ?", (sid,))
                conn.execute("DELETE FROM user WHERE StudentId = ?", (sid,))
            log_operation("user_delete", sid, "deleted")
            return True, f"User {sid} deleted."
        except Exception as exc:
            log_error("user_delete", str(exc))
            return False, "Deletion failed due to a system error."


user_service = UserService()
