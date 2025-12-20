from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, File, Form, UploadFile
from pydantic import BaseModel
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.database import get_db
from app.db.models import Task, TaskAnswerOption, TaskAttachment

router = APIRouter()


class TaskAttachmentCreate(BaseModel):
    file_path: str
    file_type: str
    description: Optional[str] = None
    order: int = 1


class TaskAttachmentResponse(BaseModel):
    id: int
    file_path: str
    file_type: str
    description: Optional[str] = None
    order: int

    class Config:
        from_attributes = True


class TaskAnswerOptionCreate(BaseModel):
    text: str
    is_correct: bool = True
    order: int = 1


class TaskAnswerOptionResponse(BaseModel):
    id: int
    text: str
    is_correct: bool
    order: int

    class Config:
        from_attributes = True


class TaskCreate(BaseModel):
    topic: str
    task_number: int
    exam_type: str
    content: str
    image_url: Optional[str] = None
    correct_answer: str
    attachments: List[TaskAttachmentCreate] = []
    answer_options: List[TaskAnswerOptionCreate] = []


class TaskUpdate(BaseModel):
    topic: Optional[str] = None
    task_number: Optional[int] = None
    exam_type: Optional[str] = None
    content: Optional[str] = None
    image_url: Optional[str] = None
    correct_answer: Optional[str] = None
    attachments: Optional[List[TaskAttachmentCreate]] = None
    answer_options: Optional[List[TaskAnswerOptionCreate]] = None


class TaskResponse(BaseModel):
    id: int
    topic: str
    task_number: int
    exam_type: str
    content: str
    image_url: Optional[str] = None
    correct_answer: str
    attachments: List[TaskAttachmentResponse] = []
    answer_options: List[TaskAnswerOptionResponse] = []

    class Config:
        from_attributes = True


@router.get("/", response_model=List[TaskResponse])
def get_tasks(
    skip: int = 0,
    limit: int = 100,
    topic: Optional[str] = None,
    exam_type: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(Task)
    if topic:
        query = query.filter(Task.topic == topic)
    if exam_type:
        query = query.filter(Task.exam_type == exam_type)
    tasks = query.offset(skip).limit(limit).all()
    return tasks


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: int, db: Session = Depends(get_db)):
    task = db.query(Task).filter(Task.id == task_id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    return task


@router.post("/", response_model=TaskResponse)
def create_task(task: TaskCreate, db: Session = Depends(get_db)):
    task_data = task.model_dump()
    attachments_data = task_data.pop("attachments", [])
    answer_options_data = task_data.pop("answer_options", [])

    db_task = Task(**task_data)
    db.add(db_task)
    db.flush()

    for index, attachment in enumerate(attachments_data, start=1):
        attachment_order = attachment.get("order") or index
        db_attachment = TaskAttachment(
            task_id=db_task.id,
            file_path=attachment["file_path"],
            file_type=attachment["file_type"],
            description=attachment.get("description"),
            order=attachment_order,
        )
        db.add(db_attachment)

    for index, answer_option in enumerate(answer_options_data, start=1):
        option_order = answer_option.get("order") or index
        db_answer_option = TaskAnswerOption(
            task_id=db_task.id,
            text=answer_option["text"],
            is_correct=answer_option.get("is_correct", True),
            order=option_order,
        )
        db.add(db_answer_option)

    db.commit()
    db.refresh(db_task)
    return db_task


@router.put("/{task_id}", response_model=TaskResponse)
def update_task(task_id: int, task_update: TaskUpdate, db: Session = Depends(get_db)):
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = task_update.model_dump(exclude_unset=True)
    attachments_data = update_data.pop("attachments", None)
    answer_options_data = update_data.pop("answer_options", None)

    for field, value in update_data.items():
        setattr(db_task, field, value)

    if attachments_data is not None:
        db.query(TaskAttachment).filter(TaskAttachment.task_id == task_id).delete()
        for index, attachment in enumerate(attachments_data, start=1):
            attachment_order = attachment.get("order") or index
            db_attachment = TaskAttachment(
                task_id=db_task.id,
                file_path=attachment["file_path"],
                file_type=attachment["file_type"],
                description=attachment.get("description"),
                order=attachment_order,
            )
            db.add(db_attachment)

    if answer_options_data is not None:
        db.query(TaskAnswerOption).filter(TaskAnswerOption.task_id == task_id).delete()
        for index, answer_option in enumerate(answer_options_data, start=1):
            option_order = answer_option.get("order") or index
            db_answer_option = TaskAnswerOption(
                task_id=db_task.id,
                text=answer_option["text"],
                is_correct=answer_option.get("is_correct", True),
                order=option_order,
            )
            db.add(db_answer_option)

    db.commit()
    db.refresh(db_task)
    return db_task


@router.delete("/{task_id}")
def delete_task(task_id: int, db: Session = Depends(get_db)):
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")
    
    db.delete(db_task)
    db.commit()
    return {"message": "Task deleted successfully"}


@router.get("/topics/list", response_model=List[str])
def get_topics(exam_type: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(Task.topic).distinct()
    if exam_type:
        query = query.filter(Task.exam_type == exam_type)
    topics = [topic[0] for topic in query.all()]
    return sorted(topics)


@router.post("/{task_id}/attachments/upload", response_model=TaskAttachmentResponse)
async def upload_task_attachment(
    task_id: int,
    file: UploadFile = File(...),
    file_type: str = Form(...),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db),
):
    db_task = db.query(Task).filter(Task.id == task_id).first()
    if not db_task:
        raise HTTPException(status_code=404, detail="Task not found")

    upload_root = Path(settings.UPLOAD_DIR)
    upload_root.mkdir(parents=True, exist_ok=True)
    task_dir = upload_root / f"task_{task_id}"
    task_dir.mkdir(parents=True, exist_ok=True)

    original_name = file.filename or "attachment"
    safe_name = original_name.replace("/", "_").replace("\\", "_")
    file_path = task_dir / safe_name

    file_bytes = await file.read()
    with open(file_path, "wb") as out_file:
        out_file.write(file_bytes)

    max_order = db.query(func.max(TaskAttachment.order)).filter(TaskAttachment.task_id == task_id).scalar()
    next_order = (max_order or 0) + 1

    public_path = f"/uploads/task_{task_id}/{safe_name}"
    db_attachment = TaskAttachment(
        task_id=task_id,
        file_path=public_path,
        file_type=file_type,
        description=description,
        order=next_order,
    )
    db.add(db_attachment)
    db.commit()
    db.refresh(db_attachment)
    return db_attachment

