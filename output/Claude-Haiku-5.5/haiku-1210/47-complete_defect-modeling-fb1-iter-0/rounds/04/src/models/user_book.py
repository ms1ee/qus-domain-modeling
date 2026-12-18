"""Circulation record entity mapped to the `user_book` table (loans and reservations)."""


class UserBook:
    """Represents one circulation record: a loan (BorrowState=1) or a reservation (BookingState>0)."""

    def __init__(self, recordId, studentId, bookId, borrowTime, returnTime=None, borrowState=0,
                 bookingState=0, createTime=None, updateTime=None):
        self.recordId = recordId
        self.studentId = studentId
        self.bookId = bookId
        self.borrowTime = borrowTime
        self.returnTime = returnTime
        self.borrowState = int(borrowState or 0)
        self.bookingState = int(bookingState or 0)
        self.createTime = createTime
        self.updateTime = updateTime

    @classmethod
    def from_row(cls, row):
        return cls(
            recordId=row.get("RecordId"),
            studentId=row.get("StudentId"),
            bookId=row.get("BookId"),
            borrowTime=row.get("BorrowTime"),
            returnTime=row.get("ReturnTime"),
            borrowState=row.get("BorrowState"),
            bookingState=row.get("BookingState"),
            createTime=row.get("CreateTime"),
            updateTime=row.get("UpdateTime"),
        )

    @property
    def is_borrowed(self):
        return self.borrowState == 1

    @property
    def is_reservation(self):
        return self.bookingState > 0 and self.borrowState == 0

    def to_dict(self):
        return {
            "RecordId": self.recordId,
            "StudentId": self.studentId,
            "BookId": self.bookId,
            "BorrowTime": self.borrowTime,
            "ReturnTime": self.returnTime,
            "BorrowState": self.borrowState,
            "BookingState": self.bookingState,
        }
