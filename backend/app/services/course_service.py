from sqlalchemy.orm import Session
from sqlalchemy import or_
from app.common.exceptions import BusinessException
from app.models.course import Course
from app.schemas.course import CourseCreateRequest, CourseUpdateRequest, CourseResponse
from app.models.schedule import Schedule


def list_course(db: Session, keywords: str | None = None) -> list[CourseResponse]:
    "课程的列表"
    query = db.query(Course)
    if keywords and keywords.strip():
        kw = f"%{keywords.strip()}%"
        query = query.filter(
            or_(
                Course.name.ilike(kw),
                Course.code.ilike(kw),
                Course.description.ilike(kw),
            )
        )
    # rows是list[Course],里面每一项都是ORM对象，字段齐全但含内部字段，比如create_time
    rows = query.order_by(Course.id.desc()).all()
    # 由于实际上用不到部分字段，因此将其重新过滤，按照CourseResponse类的字段要求
    # 重新把每一个ORM对象转为CourseResponse对象，方便操作
    # 下面的是列表递推式，CourseResponse对象可以调用这个函数，是因为继承了BaseModel
    # CourseResponse.model_validate()的作用是把每一个ORM对象转为CourseResponse对象
    return [CourseResponse.model_validate(row) for row in rows]


def create_course(db: Session, data: CourseCreateRequest) -> CourseResponse:
    "新增课程"
    if not data.code.strip():
        raise BusinessException(message="课程编码必传")
    exist = db.query(Course).filter(Course.code == data.code.strip()).first()
    if exist:
        raise BusinessException(message="课程编码已存在")

    # 创建Course实例，将需要新增的参数写入实例
    course = Course(
        name=data.name.strip(),
        code=data.code.strip(),
        description=(data.description or "").strip() or None,
        status=data.status if data.status in (0, 1) else 1,
    )
    # 数据库三件套，新增，提交，刷新，这里新增相当于写好了sql语句但没提交
    db.add(course)
    db.commit()
    db.refresh(course)
    return CourseResponse.model_validate(course)


def update_course(
    db: Session, course_id: int, data: CourseUpdateRequest
) -> CourseResponse:
    "更新课程"
    row = db.query(Course).filter(Course.id == course_id).first()
    if not row:
        raise BusinessException(message="课程不存在")
    payload = data.model_dump(exclude_none=True)
    if "name" in payload:
        payload["name"] = payload["name"].strip()
    if "code" in payload:
        code = payload["code"].strip()
        conflict = (
            db.query(Course).filter(Course.code == code, Course.id != course_id).first()
        )
        if conflict:
            raise BusinessException(message="课程编号已存在")
        payload["code"] = code
    if "description" in payload:
        payload["description"] = payload["description"].strip()

    for field, value in payload.items():
        setattr(row, field, value)
    db.commit()
    db.refresh(row)
    return CourseResponse.model_validate(row)


def delete_course(db: Session, course_id: int):
    row = db.query(Course).filter(Course.id == course_id).first()
    if not row:
        raise BusinessException(message="课程不存在")
    used = db.query(Schedule).filter(Schedule.course_id == course_id).first()
    if used:
        raise BusinessException(message="该课程已关联课表，无法删除")
    db.delete(row)
    db.commit()
