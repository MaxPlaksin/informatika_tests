#!/usr/bin/env python3
"""
Скрипт для импорта задач из PDF файлов (Зорина ОГЭ, Крылов ЕГЭ)
и создания их в базе данных с привязкой к файлам из архива.
"""

import os
import sys
import zipfile
import re
from pathlib import Path
from typing import List, Dict, Optional, Tuple
import pdfplumber
from sqlalchemy.orm import Session

# Добавляем путь к приложению
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from app.db.database import SessionLocal, engine
from app.db.models import Base, Task, TaskAttachment, TaskAnswerOption
from app.core.config import settings

# Создаем таблицы если их нет
try:
    Base.metadata.create_all(bind=engine)
except Exception as e:
    print(f"Предупреждение: не удалось подключиться к БД: {e}")
    print("Убедитесь, что PostgreSQL запущен и DATABASE_URL настроен правильно в .env")
    sys.exit(1)


def extract_text_from_pdf(pdf_path: str) -> str:
    """Извлекает весь текст из PDF файла."""
    text = ""
    try:
        with pdfplumber.open(pdf_path) as pdf:
            for page in pdf.pages:
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        print(f"Ошибка при чтении PDF {pdf_path}: {e}")
    return text


def parse_task_from_text(text: str, task_pattern: str = r"Задание\s+(\d+)") -> List[Dict]:
    """
    Парсит задачи из текста PDF.
    Ищет структуру: Задание N -> текст -> ответ
    """
    tasks = []
    
    # Паттерн для поиска заданий
    task_matches = list(re.finditer(task_pattern, text, re.IGNORECASE))
    
    for i, match in enumerate(task_matches):
        task_num = int(match.group(1))
        start_pos = match.end()
        
        # Ищем конец текущего задания (начало следующего или конец текста)
        if i + 1 < len(task_matches):
            end_pos = task_matches[i + 1].start()
        else:
            end_pos = len(text)
        
        task_text = text[start_pos:end_pos].strip()
        
        # Ищем ответ в тексте задания
        answer_patterns = [
            r"Ответ[:\s]+([^\n]+)",
            r"ответ[:\s]+([^\n]+)",
            r"ОТВЕТ[:\s]+([^\n]+)",
        ]
        
        answer = None
        for pattern in answer_patterns:
            answer_match = re.search(pattern, task_text, re.IGNORECASE)
            if answer_match:
                answer = answer_match.group(1).strip()
                # Убираем ответ из текста задания
                task_text = re.sub(pattern, "", task_text, flags=re.IGNORECASE).strip()
                break
        
        if task_text and answer:
            tasks.append({
                "task_number": task_num,
                "content": task_text,
                "correct_answer": answer,
            })
    
    return tasks


def extract_tasks_from_zorina(pdf_path: str) -> List[Dict]:
    """Извлекает задачи из книги Зорина (ОГЭ)."""
    print(f"Обработка файла Зорина: {pdf_path}")
    text = extract_text_from_pdf(pdf_path)
    
    # Для ОГЭ используем паттерн "Задание" или "Задача"
    tasks = parse_task_from_text(text, r"Задание\s+(\d+)|Задача\s+(\d+)")
    
    # Определяем тему из текста (если есть)
    topics = []
    topic_patterns = [
        r"Тема[:\s]+([^\n]+)",
        r"Раздел[:\s]+([^\n]+)",
    ]
    
    for pattern in topic_patterns:
        topic_matches = re.findall(pattern, text, re.IGNORECASE)
        topics.extend(topic_matches)
    
    # Если темы не найдены, используем общую
    default_topic = "Общая тема" if not topics else topics[0].strip()
    
    result = []
    for task in tasks:
        result.append({
            **task,
            "exam_type": "ОГЭ",
            "topic": default_topic,
            "source": "Зорина Е.М. - ОГЭ 2016",
        })
    
    return result


def extract_tasks_from_krylov(pdf_path: str) -> List[Dict]:
    """Извлекает задачи из книги Крылов (ЕГЭ)."""
    print(f"Обработка файла Крылов: {pdf_path}")
    text = extract_text_from_pdf(pdf_path)
    
    # Для ЕГЭ ищем варианты и задания внутри них
    tasks = []
    
    # Паттерн для вариантов
    variant_pattern = r"Вариант\s+(\d+)|Вар\.\s+(\d+)"
    variant_matches = list(re.finditer(variant_pattern, text, re.IGNORECASE))
    
    for i, variant_match in enumerate(variant_matches):
        variant_num = variant_match.group(1) or variant_match.group(2)
        start_pos = variant_match.end()
        
        if i + 1 < len(variant_matches):
            end_pos = variant_matches[i + 1].start()
        else:
            end_pos = len(text)
        
        variant_text = text[start_pos:end_pos]
        
        # Ищем задания в варианте
        variant_tasks = parse_task_from_text(variant_text, r"Задание\s+(\d+)")
        
        for task in variant_tasks:
            tasks.append({
                **task,
                "variant": int(variant_num),
            })
    
    # Если варианты не найдены, парсим как обычные задания
    if not tasks:
        tasks = parse_task_from_text(text, r"Задание\s+(\d+)")
    
    result = []
    for task in tasks:
        variant = task.get("variant", None)
        topic = f"Вариант {variant}" if variant else "Общая тема"
        
        result.append({
            "task_number": task["task_number"],
            "content": task["content"],
            "correct_answer": task["correct_answer"],
            "exam_type": "ЕГЭ",
            "topic": topic,
            "source": "Крылов С.С. - ЕГЭ-2024",
            "variant": variant,
        })
    
    return result


def extract_archive_files(zip_path: str, extract_to: str) -> Dict[str, List[str]]:
    """
    Распаковывает архив и возвращает словарь:
    {номер_задания: [список_путей_к_файлам]}
    """
    task_files = {}
    
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            # Получаем список файлов
            file_list = zip_ref.namelist()
            
            for file_name in file_list:
                # Пытаемся определить номер задания из имени файла
                # Примеры: "Задание 9/...", "26var01.txt", "24var03.txt"
                task_num_match = re.search(r'(\d+)', file_name)
                if task_num_match:
                    task_num = int(task_num_match.group(1))
                    
                    # Извлекаем файл
                    try:
                        # Исправляем кодировку имени файла
                        safe_name = file_name.encode('cp437').decode('utf-8', errors='ignore')
                        safe_name = safe_name.replace('/', '_').replace('\\', '_')
                        
                        extract_path = Path(extract_to) / safe_name
                        extract_path.parent.mkdir(parents=True, exist_ok=True)
                        
                        with zip_ref.open(file_name) as source:
                            with open(extract_path, 'wb') as target:
                                target.write(source.read())
                        
                        # Определяем тип файла
                        ext = Path(file_name).suffix.lower()
                        file_type = "document"
                        if ext in ['.jpg', '.jpeg', '.png', '.gif', '.bmp']:
                            file_type = "image"
                        elif ext in ['.pdf']:
                            file_type = "document"
                        elif ext in ['.xls', '.xlsx', '.csv', '.ods']:
                            file_type = "spreadsheet"
                        elif ext in ['.txt']:
                            file_type = "text"
                        elif ext in ['.zip', '.rar']:
                            file_type = "archive"
                        
                        # Сохраняем путь относительно uploads
                        relative_path = f"/uploads/task_files/{safe_name}"
                        
                        if task_num not in task_files:
                            task_files[task_num] = []
                        
                        task_files[task_num].append({
                            "file_path": relative_path,
                            "file_type": file_type,
                            "description": Path(file_name).name,
                        })
                    except Exception as e:
                        print(f"Ошибка при извлечении файла {file_name}: {e}")
                        continue
    except Exception as e:
        print(f"Ошибка при распаковке архива: {e}")
    
    return task_files


def create_task_in_db(
    db: Session,
    task_data: Dict,
    attachments: Optional[List[Dict]] = None
) -> Task:
    """Создает задачу в базе данных."""
    # Проверяем, не существует ли уже такая задача
    existing = db.query(Task).filter(
        Task.task_number == task_data["task_number"],
        Task.exam_type == task_data["exam_type"],
        Task.topic == task_data["topic"]
    ).first()
    
    if existing:
        print(f"Задача {task_data['task_number']} ({task_data['exam_type']}, {task_data['topic']}) уже существует, пропускаем")
        return existing
    
    # Создаем задачу
    db_task = Task(
        topic=task_data["topic"],
        task_number=task_data["task_number"],
        exam_type=task_data["exam_type"],
        content=task_data["content"],
        correct_answer=task_data["correct_answer"],
    )
    db.add(db_task)
    db.flush()
    
    # Добавляем вложения если есть
    if attachments:
        for idx, attachment in enumerate(attachments, start=1):
            db_attachment = TaskAttachment(
                task_id=db_task.id,
                file_path=attachment["file_path"],
                file_type=attachment["file_type"],
                description=attachment.get("description"),
                order=idx,
            )
            db.add(db_attachment)
    
    db.commit()
    db.refresh(db_task)
    
    print(f"✓ Создана задача {db_task.task_number} ({db_task.exam_type}, {db_task.topic})")
    return db_task


def main():
    """Основная функция импорта."""
    print("=" * 60)
    print("Импорт задач из PDF файлов")
    print("=" * 60)
    
    # Пути к файлам
    base_dir = Path(__file__).parent.parent
    zorina_pdf = base_dir / "Зорина Е.М. - ОГЭ 2016. Информатика. Тематические тренировочные задания - 9 класс [2015].pdf"
    krylov_pdf = base_dir / "Крылов С.С. - ЕГЭ-2024. Информатика. Типовые экзаменационные варианты. 20 вариантов - 2023.pdf"
    archive_zip = base_dir / "Файлы к заданиям-20251217T121810Z-1-001.zip"
    
    uploads_dir = base_dir / "backend" / "uploads" / "task_files"
    uploads_dir.mkdir(parents=True, exist_ok=True)
    
    # Распаковываем архив с файлами
    print("\n1. Распаковка архива с файлами к заданиям...")
    task_files_map = {}
    if archive_zip.exists():
        task_files_map = extract_archive_files(str(archive_zip), str(uploads_dir))
        print(f"   Найдено файлов для {len(task_files_map)} заданий")
    else:
        print(f"   Архив не найден: {archive_zip}")
    
    db = SessionLocal()
    
    try:
        # Обрабатываем Зорина (ОГЭ)
        if zorina_pdf.exists():
            print("\n2. Обработка книги Зорина (ОГЭ)...")
            zorina_tasks = extract_tasks_from_zorina(str(zorina_pdf))
            print(f"   Найдено задач: {len(zorina_tasks)}")
            
            for task_data in zorina_tasks:
                # Ищем файлы для этого задания
                attachments = task_files_map.get(task_data["task_number"], [])
                create_task_in_db(db, task_data, attachments if attachments else None)
        else:
            print(f"\n2. Файл Зорина не найден: {zorina_pdf}")
        
        # Обрабатываем Крылов (ЕГЭ)
        if krylov_pdf.exists():
            print("\n3. Обработка книги Крылов (ЕГЭ)...")
            krylov_tasks = extract_tasks_from_krylov(str(krylov_pdf))
            print(f"   Найдено задач: {len(krylov_tasks)}")
            
            for task_data in krylov_tasks:
                # Ищем файлы для этого задания
                attachments = task_files_map.get(task_data["task_number"], [])
                create_task_in_db(db, task_data, attachments if attachments else None)
        else:
            print(f"\n3. Файл Крылов не найден: {krylov_pdf}")
        
        print("\n" + "=" * 60)
        print("Импорт завершен!")
        print("=" * 60)
        
    except Exception as e:
        print(f"\nОшибка при импорте: {e}")
        import traceback
        traceback.print_exc()
        db.rollback()
    finally:
        db.close()


if __name__ == "__main__":
    main()

