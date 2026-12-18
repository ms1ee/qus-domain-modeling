"""Multi-condition book search."""
from utils.database import DatabaseError, db_manager
from utils.logger import log_error


def _escape_like(text):
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _clean(value):
    if value is None:
        return None
    text = str(value).strip()
    return text or None


class SearchService:
    def search_books(self, title=None, author=None, category=None, book_id=None, publisher=None):
        """Search books. Title is a fuzzy match; other conditions are exact matches.

        All supplied conditions are combined with AND. No condition returns every book.
        """
        clauses = []
        params = []
        title = _clean(title)
        author = _clean(author)
        category = _clean(category)
        book_id = _clean(book_id)
        publisher = _clean(publisher)
        if title:
            clauses.append("BookName LIKE ? ESCAPE '\\'")
            params.append(f"%{_escape_like(title)}%")
        if author:
            clauses.append("Auth = ?")
            params.append(author)
        if category:
            clauses.append("Category = ?")
            params.append(category)
        if book_id:
            clauses.append("BookId = ?")
            params.append(book_id)
        if publisher:
            clauses.append("Publisher = ?")
            params.append(publisher)
        sql = "SELECT * FROM book"
        if clauses:
            sql += " WHERE " + " AND ".join(clauses)
        sql += " ORDER BY BookName, BookId"
        try:
            return db_manager.execute_query(sql, params)
        except DatabaseError as exc:
            log_error("search_books", str(exc))
            return []


search_service = SearchService()
