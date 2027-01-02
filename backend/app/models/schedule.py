from datetime import date
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import ForeignKey, Integer, String, Date
from app.database import Base


class Schedule(Base):
    __tablename__ = "schedules"
    __table_args__ = {"comment": "课表信息"}

    user_id: Mapped[int] = mapped_column(
        # 外键表示该值必须来自user表里真实存在的id,不能填一个不存在的
        ForeignKey("users.id"),
        comment="学生id",
        nullable=False,
    )

    class_date: Mapped[date] = mapped_column(Date, comment="上课日期", nullable=False)
    period: Mapped[str] = mapped_column(String(50), comment="课程节次", nullable=False)
    course_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("courses.id"), comment="课程id", nullable=False
    )
    location: Mapped[str] = mapped_column(
        String(50), comment="上课地点", nullable=False
    )
