from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy import String
from app.database import Base

# 本文件定义ORM映射：Course类对应course表，属性对应字段
# 有了映射就不用手写sql，创建实例，改属性，查询都通过Session操作对象
# 查询结果也会自动装配为Course对象返回


class Course(Base):
    __tablename__ = "courses"
    __table_args__ = {"comment": "课程信息表"}

    name: Mapped[str] = mapped_column(String(50), comment="课程名称", nullable=False)
    code: Mapped[str] = mapped_column(String(50), comment="课程编码", nullable=False)
    description: Mapped[str] = mapped_column(
        String(255), comment="课程简介", nullable=True
    )
    status: Mapped[int] = mapped_column(default=1, comment="状态：0-停用，1-正常")
