from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.database import get_db
from app.db.models import Task, TestAnswer, TestAttempt, TestVariant

router = APIRouter()


def normalize_answer(answer: Optional[str]) -> str:
    if answer is None:
        return ""
    return str(answer).strip().lower()


class AnswerSubmit(BaseModel):
    task_id: int
    student_answer: str


class TestSubmit(BaseModel):
    student_name: Optional[str] = None
    answers: List[AnswerSubmit]


class AnswerResult(BaseModel):
    task_id: int
    task_content: str
    task_image_url: Optional[str]
    student_answer: Optional[str]
    correct_answer: str
    is_correct: bool


class TestResultResponse(BaseModel):
    attempt_id: int
    total_score: int
    max_score: int
    answers: List[AnswerResult]


class TestAttemptResponse(BaseModel):
    id: int
    test_variant_id: int
    test_variant_name: str
    student_name: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]
    is_completed: bool
    total_score: int
    max_score: int
    
    class Config:
        from_attributes = True


@router.post("/submit/{share_link}", response_model=TestResultResponse)
def submit_test(
    share_link: str,
    test_submit: TestSubmit,
    db: Session = Depends(get_db)
):
    variant = db.query(TestVariant).filter(
        TestVariant.share_link == share_link,
        TestVariant.is_active == True
    ).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    
    attempt = TestAttempt(
        test_variant_id=variant.id,
        student_name=test_submit.student_name,
        is_completed=True,
        completed_at=datetime.utcnow()
    )
    db.add(attempt)
    db.flush()
    
    variant_tasks = sorted(variant.tasks, key=lambda x: x.order)
    total_score = 0
    max_score = len(variant_tasks)
    answer_results = []
    
    for variant_task in variant_tasks:
        task = variant_task.task
        student_answer_obj = next(
            (a for a in test_submit.answers if a.task_id == task.id),
            None
        )
        student_answer = student_answer_obj.student_answer if student_answer_obj else None

        is_correct = False
        normalized_student_answer = normalize_answer(student_answer)
        if normalized_student_answer:
            if task.answer_options:
                is_correct = any(
                    normalize_answer(option.text) == normalized_student_answer and option.is_correct
                    for option in task.answer_options
                )
            else:
                is_correct = normalized_student_answer == normalize_answer(task.correct_answer)
        
        if is_correct:
            total_score += 1
        
        answer = TestAnswer(
            attempt_id=attempt.id,
            task_id=task.id,
            student_answer=student_answer,
            is_correct=is_correct,
            points=1 if is_correct else 0
        )
        db.add(answer)
        
        answer_results.append(AnswerResult(
            task_id=task.id,
            task_content=task.content,
            task_image_url=task.image_url,
            student_answer=student_answer,
            correct_answer=task.correct_answer,
            is_correct=is_correct
        ))
    
    attempt.total_score = total_score
    attempt.max_score = max_score
    
    db.commit()
    db.refresh(attempt)
    
    return TestResultResponse(
        attempt_id=attempt.id,
        total_score=total_score,
        max_score=max_score,
        answers=answer_results
    )


@router.get("/variant/{variant_id}", response_model=List[TestAttemptResponse])
def get_attempts_by_variant(variant_id: int, db: Session = Depends(get_db)):
    variant = db.query(TestVariant).filter(TestVariant.id == variant_id).first()
    if not variant:
        raise HTTPException(status_code=404, detail="Test variant not found")
    
    attempts = db.query(TestAttempt).filter(
        TestAttempt.test_variant_id == variant_id
    ).order_by(TestAttempt.completed_at.desc()).all()
    
    result = []
    for attempt in attempts:
        result.append(TestAttemptResponse(
            id=attempt.id,
            test_variant_id=attempt.test_variant_id,
            test_variant_name=variant.name,
            student_name=attempt.student_name,
            started_at=attempt.started_at,
            completed_at=attempt.completed_at,
            is_completed=attempt.is_completed,
            total_score=attempt.total_score,
            max_score=attempt.max_score
        ))
    
    return result


@router.get("/attempt/{attempt_id}/details", response_model=TestResultResponse)
def get_attempt_details(attempt_id: int, db: Session = Depends(get_db)):
    attempt = db.query(TestAttempt).filter(TestAttempt.id == attempt_id).first()
    if not attempt:
        raise HTTPException(status_code=404, detail="Attempt not found")
    
    answers = db.query(TestAnswer).filter(TestAnswer.attempt_id == attempt_id).all()
    
    answer_results = []
    for answer in answers:
        task = answer.task
        answer_results.append(AnswerResult(
            task_id=task.id,
            task_content=task.content,
            task_image_url=task.image_url,
            student_answer=answer.student_answer,
            correct_answer=task.correct_answer,
            is_correct=answer.is_correct
        ))
    
    return TestResultResponse(
        attempt_id=attempt.id,
        total_score=attempt.total_score,
        max_score=attempt.max_score,
        answers=answer_results
    )

