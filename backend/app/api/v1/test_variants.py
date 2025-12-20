import secrets
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Task, TestVariant, TestVariantTask

router = APIRouter()


class TestVariantCreate(BaseModel):
    name: str
    description: Optional[str] = None
    exam_type: str
    task_ids: List[int]


class TestVariantUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    is_active: Optional[bool] = None
    task_ids: Optional[List[int]] = None


class TestVariantTaskResponse(BaseModel):
    id: int
    order: int
    task: dict
    
    class Config:
        from_attributes = True


class TestVariantResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    exam_type: str
    share_link: str
    is_active: bool
    tasks: List[TestVariantTaskResponse] = []
    
    class Config:
        from_attributes = True


class PublicTaskAttachment(BaseModel):
    id: int
    file_path: str
    file_type: str
    description: Optional[str] = None
    order: int


class PublicTask(BaseModel):
    id: int
    topic: str
    task_number: int
    content: str
    image_url: Optional[str] = None
    attachments: List[PublicTaskAttachment] = []


class TestVariantPublicResponse(BaseModel):
    id: int
    name: str
    description: Optional[str] = None
    exam_type: str
    tasks: List[PublicTask] = []
    
    class Config:
        from_attributes = True


def generate_share_link() -> str:
    return secrets.token_urlsafe(16)


@router.get("/", response_model=List[TestVariantResponse])
def get_test_variants(
    skip: int = 0,
    limit: int = 100,
    db: Session = Depends(get_db)
):
    variants = db.query(TestVariant).offset(skip).limit(limit).all()
    return variants


@router.get("/{variant_id}", response_model=TestVariantResponse)
def get_test_variant(variant_id: int, db: Session = Depends(get_db)):
    variant = db.query(TestVariant).filter(TestVariant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    return variant


@router.get("/share/{share_link}", response_model=TestVariantPublicResponse)
def get_test_variant_by_link(share_link: str, db: Session = Depends(get_db)):
    variant = db.query(TestVariant).filter(
        TestVariant.share_link == share_link,
        TestVariant.is_active == True
    ).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    
    tasks_data: List[PublicTask] = []
    for variant_task in sorted(variant.tasks, key=lambda x: x.order):
        task = variant_task.task
        attachments: List[PublicTaskAttachment] = []
        for attachment in sorted(task.attachments, key=lambda a: a.order):
            attachments.append(
                PublicTaskAttachment(
                    id=attachment.id,
                    file_path=attachment.file_path,
                    file_type=attachment.file_type,
                    description=attachment.description,
                    order=attachment.order,
                )
            )
        tasks_data.append(
            PublicTask(
                id=task.id,
                topic=task.topic,
                task_number=task.task_number,
                content=task.content,
                image_url=task.image_url,
                attachments=attachments,
            )
        )
    
    return {
        "id": variant.id,
        "name": variant.name,
        "description": variant.description,
        "exam_type": variant.exam_type,
        "tasks": tasks_data
    }


@router.post("/", response_model=TestVariantResponse)
def create_test_variant(variant: TestVariantCreate, db: Session = Depends(get_db)):
    share_link = generate_share_link()
    
    db_variant = TestVariant(
        name=variant.name,
        description=variant.description,
        exam_type=variant.exam_type,
        share_link=share_link
    )
    db.add(db_variant)
    db.flush()
    
    for order, task_id in enumerate(variant.task_ids, start=1):
        task = db.query(Task).filter(Task.id == task_id).first()
        if not task:
            raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
        
        variant_task = TestVariantTask(
            test_variant_id=db_variant.id,
            task_id=task_id,
            order=order
        )
        db.add(variant_task)
    
    db.commit()
    db.refresh(db_variant)
    return db_variant


@router.put("/{variant_id}", response_model=TestVariantResponse)
def update_test_variant(
    variant_id: int,
    variant_update: TestVariantUpdate,
    db: Session = Depends(get_db)
):
    db_variant = db.query(TestVariant).filter(TestVariant.id == variant_id).first()
    if not db_variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    
    update_data = variant_update.model_dump(exclude_unset=True)
    task_ids = update_data.pop("task_ids", None)
    
    for field, value in update_data.items():
        setattr(db_variant, field, value)
    
    if task_ids is not None:
        db.query(TestVariantTask).filter(
            TestVariantTask.test_variant_id == variant_id
        ).delete()
        
        for order, task_id in enumerate(task_ids, start=1):
            task = db.query(Task).filter(Task.id == task_id).first()
            if not task:
                raise HTTPException(status_code=404, detail=f"Task {task_id} not found")
            
            variant_task = TestVariantTask(
                test_variant_id=variant_id,
                task_id=task_id,
                order=order
            )
            db.add(variant_task)
    
    db.commit()
    db.refresh(db_variant)
    return db_variant


@router.delete("/{variant_id}")
def delete_test_variant(variant_id: int, db: Session = Depends(get_db)):
    db_variant = db.query(TestVariant).filter(TestVariant.id == variant_id).first()
    if not db_variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    
    db.delete(db_variant)
    db.commit()
    return {"message": "Test variant deleted successfully"}

