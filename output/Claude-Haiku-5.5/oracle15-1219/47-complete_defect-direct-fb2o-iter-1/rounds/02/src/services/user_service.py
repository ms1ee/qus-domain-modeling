"""User account management: registration, queries, updates, deletion and privileges."""

from utils.database import db_manager, run_business_transaction, BusinessError
from utils.encrypt import encryptor
from utils.logger import log_operation
from utils.validators import validator, first_error, clean_text
from services.borrow_service import drop_reservation


def _public(row):
    """Return a user record without the password hash."""
    if row is None:
        return None
    return {k: v for k, v in row.items() if k != "Password"}


class UserService:
    def register_user(self, student_id, name, password, tel=None):
        """Register a regular user. Returns (success, message)."""
        student_id = clean_text(student_id)
        name = clean_text(name)
        tel = clean_text(tel) or None
        err = first_error([
            validator.validate_student_id(student_id),
            validator.validate_name(name),
            validator.validate_password(password),
            validator.validate_tel(tel),
        ])
        if err:
            return False, err

        password_hash = encryptor.md5_hash(password)

        def work(conn):
            if conn.execute('SELECT 1 FROM "user" WHERE StudentId = ?', (student_id,)).fetchone():
                raise BusinessError(f"Student ID {student_id} is already registered.")
            conn.execute(
                'INSERT INTO "user" (StudentId, Name, Password, IsAdmin, tel) VALUES (?, ?, ?, 0, ?)',
                (student_id, name, password_hash, tel),
            )
            return f"Registration successful! Welcome, {name}. Your student ID is {student_id}."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("REGISTER", student_id, f"name={name}")
        return ok, msg

    def get_user_by_id(self, student_id):
        rows = db_manager.execute_query('SELECT * FROM "user" WHERE StudentId = ?',
                                        (clean_text(student_id),))
        return _public(rows[0]) if rows else None

    def get_all_users(self):
        return db_manager.execute_query(
            'SELECT StudentId, Name, IsAdmin, tel, CreateTime, UpdateTime FROM "user" ORDER BY StudentId'
        )

    def count_users(self):
        return db_manager.execute_query('SELECT COUNT(*) AS n FROM "user"')[0]["n"]

    def count_admins(self):
        return db_manager.execute_query('SELECT COUNT(*) AS n FROM "user" WHERE IsAdmin = 1')[0]["n"]

    def update_user(self, student_id, name=None, password=None, tel=None):
        """Update the given fields (None = leave unchanged). Returns (success, message)."""
        student_id = clean_text(student_id)
        checks, assignments, params = [], [], []
        if name is not None:
            name = clean_text(name)
            checks.append(validator.validate_name(name))
            assignments.append("Name = ?")
            params.append(name)
        if password is not None:
            checks.append(validator.validate_password(password))
            assignments.append("Password = ?")
            params.append(encryptor.md5_hash(password))
        if tel is not None:
            tel = clean_text(tel) or None
            checks.append(validator.validate_tel(tel))
            assignments.append("tel = ?")
            params.append(tel)
        err = first_error(checks)
        if err:
            return False, err
        if not assignments:
            return False, "No changes were specified."

        def work(conn):
            if not conn.execute('SELECT 1 FROM "user" WHERE StudentId = ?', (student_id,)).fetchone():
                raise BusinessError(f"User {student_id} does not exist.")
            sql = (f'UPDATE "user" SET {", ".join(assignments)}, UpdateTime = CURRENT_TIMESTAMP '
                   "WHERE StudentId = ?")
            conn.execute(sql, (*params, student_id))
            return f"User {student_id} updated successfully."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("UPDATE_USER", student_id, "user information updated")
        return ok, msg

    def delete_user(self, student_id):
        """Delete a user and their history. Refused while books are on loan."""
        student_id = clean_text(student_id)
        err = validator.validate_student_id(student_id)[1]
        if err:
            return False, err

        def work(conn):
            if not conn.execute('SELECT 1 FROM "user" WHERE StudentId = ?', (student_id,)).fetchone():
                raise BusinessError(f"User {student_id} does not exist.")
            active = conn.execute(
                "SELECT COUNT(*) AS n FROM user_book WHERE StudentId = ? AND BorrowState = 1",
                (student_id,),
            ).fetchone()["n"]
            if active:
                raise BusinessError(f"User {student_id} still has {active} unreturned book(s). "
                                    "They must return all books before deletion.")
            reservations = conn.execute(
                "SELECT BookId FROM user_book WHERE StudentId = ? AND BorrowState = 0 AND BookingState > 0",
                (student_id,),
            ).fetchall()
            for row in reservations:
                drop_reservation(conn, student_id, row["BookId"])
            conn.execute("DELETE FROM user_book WHERE StudentId = ?", (student_id,))
            conn.execute('DELETE FROM "user" WHERE StudentId = ?', (student_id,))
            return f"User {student_id} has been deleted."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("DELETE_USER", student_id, "user deleted")
        return ok, msg

    def set_admin(self, student_id, is_admin):
        """Grant or revoke administrator privilege. Returns (success, message)."""
        student_id = clean_text(student_id)
        err = validator.validate_student_id(student_id)[1]
        if err:
            return False, err

        def work(conn):
            row = conn.execute('SELECT IsAdmin FROM "user" WHERE StudentId = ?', (student_id,)).fetchone()
            if row is None:
                raise BusinessError(f"User {student_id} does not exist.")
            if not is_admin and int(row["IsAdmin"] or 0) == 1:
                remaining = conn.execute('SELECT COUNT(*) AS n FROM "user" WHERE IsAdmin = 1').fetchone()["n"]
                if remaining <= 1:
                    raise BusinessError("At least one administrator must remain in the system.")
            conn.execute(
                'UPDATE "user" SET IsAdmin = ?, UpdateTime = CURRENT_TIMESTAMP WHERE StudentId = ?',
                (1 if is_admin else 0, student_id),
            )
            role = "administrator" if is_admin else "regular user"
            return f"User {student_id} is now a {role}."

        ok, msg = run_business_transaction(work)
        if ok:
            log_operation("SET_PRIVILEGE", student_id, f"is_admin={bool(is_admin)}")
        return ok, msg


user_service = UserService()
