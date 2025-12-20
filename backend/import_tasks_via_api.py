#!/usr/bin/env python3
"""
Скрипт для импорта задач из PDF файлов через API.
Работает через HTTP запросы к запущенному backend серверу.
"""

import os
import sys
import zipfile
import re
import requests
from pathlib import Path
from typing import List, Dict, Optional
import pdfplumber

# URL API
API_BASE_URL = "http://localhost:8000/api/v1"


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


def parse_tasks_from_text(text: str, exam_type: str = "ОГЭ") -> List[Dict]:
    """
    Парсит задачи из текста PDF.
    Ищет структуру: Задание N -> текст -> ответ
    """
    tasks = []
    
    # Паттерн для поиска заданий (более гибкий)
    task_patterns = [
        r"Задание\s+(\d+)",
        r"Задача\s+(\d+)",
        r"№\s*(\d+)",
    ]
    
    all_matches = []
    for pattern in task_patterns:
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        all_matches.extend(matches)
    
    # Сортируем по позиции в тексте
    all_matches.sort(key=lambda x: x.start())
    
    for i, match in enumerate(all_matches):
        task_num = int(match.group(1))
        start_pos = match.end()
        
        # Ищем конец текущего задания
        if i + 1 < len(all_matches):
            end_pos = all_matches[i + 1].start()
        else:
            end_pos = len(text)
        
        task_text = text[start_pos:end_pos].strip()
        
        # Очищаем от лишних пробелов и переносов
        task_text = re.sub(r'\n{3,}', '\n\n', task_text)
        task_text = re.sub(r' +', ' ', task_text)
        
        # Ищем ответ в тексте задания
        answer_patterns = [
            r"Ответ[:\s]+([^\n\.]+)",
            r"ответ[:\s]+([^\n\.]+)",
            r"ОТВЕТ[:\s]+([^\n\.]+)",
            r"Ответ\.\s*([^\n]+)",
        ]
        
        answer = None
        answer_pos = len(task_text)
        
        for pattern in answer_patterns:
            answer_match = re.search(pattern, task_text, re.IGNORECASE)
            if answer_match:
                answer = answer_match.group(1).strip()
                answer_pos = answer_match.start()
                # Убираем ответ из текста задания
                task_text = task_text[:answer_pos].strip()
                break
        
        # Если ответ не найден, пытаемся найти в конце
        if not answer:
            lines = task_text.split('\n')
            for line in reversed(lines[-3:]):
                if re.search(r'ответ|answer', line, re.IGNORECASE):
                    answer_match = re.search(r'[:\s]+(.+)', line, re.IGNORECASE)
                    if answer_match:
                        answer = answer_match.group(1).strip()
                        break
        
        # Минимальная длина текста задачи
        if len(task_text) > 20 and answer:
            tasks.append({
                "task_number": task_num,
                "content": task_text,
                "correct_answer": answer,
            })
    
    return tasks


def extract_archive_files(zip_path: str, extract_to: str) -> Dict[int, List[Dict]]:
    """
    Распаковывает архив и возвращает словарь:
    {номер_задания: [список_файлов]}
    """
    task_files = {}
    
    try:
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            file_list = zip_ref.namelist()
            
            for file_name in file_list:
                # Пытаемся определить номер задания из имени файла
                # Примеры: "Задание 9/...", "26var01.txt", "24var03.txt"
                task_num_match = re.search(r'(\d+)', file_name)
                if task_num_match:
                    task_num = int(task_num_match.group(1))
                    
                    try:
                        # Безопасное имя файла
                        safe_name = file_name.encode('cp437', errors='ignore').decode('utf-8', errors='ignore')
                        safe_name = safe_name.replace('/', '_').replace('\\', '_')
                        safe_name = re.sub(r'[^\w\.\-]', '_', safe_name)
                        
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
                        
                        relative_path = f"/uploads/task_files/{safe_name}"
                        
                        if task_num not in task_files:
                            task_files[task_num] = []
                        
                        task_files[task_num].append({
                            "file_path": relative_path,
                            "file_type": file_type,
                            "description": Path(file_name).name,
                            "order": len(task_files[task_num]) + 1,
                        })
                    except Exception as e:
                        print(f"  Ошибка при извлечении {file_name}: {e}")
                        continue
    except Exception as e:
        print(f"Ошибка при распаковке архива: {e}")
    
    return task_files


def create_task_via_api(task_data: Dict, attachments: Optional[List[Dict]] = None) -> bool:
    """Создает задачу через API."""
    try:
        payload = {
            "topic": task_data["topic"],
            "task_number": task_data["task_number"],
            "exam_type": task_data["exam_type"],
            "content": task_data["content"],
            "correct_answer": task_data["correct_answer"],
            "attachments": attachments or [],
            "answer_options": [],
        }
        
        response = requests.post(f"{API_BASE_URL}/tasks", json=payload)
        
        if response.status_code == 200 or response.status_code == 201:
            print(f"  ✓ Задача {task_data['task_number']} ({task_data['exam_type']}, {task_data['topic']})")
            return True
        else:
            print(f"  ✗ Ошибка создания задачи {task_data['task_number']}: {response.status_code} - {response.text[:100]}")
            return False
    except Exception as e:
        print(f"  ✗ Ошибка при создании задачи {task_data['task_number']}: {e}")
        return False


def main():
    """Основная функция импорта."""
    print("=" * 60)
    print("Импорт задач из PDF файлов через API")
    print("=" * 60)
    
    # Проверяем доступность API
    try:
        response = requests.get(f"{API_BASE_URL}/tasks?limit=1", timeout=5)
        if response.status_code != 200:
            print(f"Ошибка: API недоступен (код {response.status_code})")
            print("Убедитесь, что backend сервер запущен на http://localhost:8000")
            return
    except Exception as e:
        print(f"Ошибка: не удалось подключиться к API: {e}")
        print("Убедитесь, что backend сервер запущен на http://localhost:8000")
        return
    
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
    
    # Обрабатываем Зорина (ОГЭ)
    if zorina_pdf.exists():
        print("\n2. Обработка книги Зорина (ОГЭ)...")
        text = extract_text_from_pdf(str(zorina_pdf))
        tasks = parse_tasks_from_text(text, "ОГЭ")
        print(f"   Найдено задач: {len(tasks)}")
        
        # Определяем тему (попробуем найти в тексте)
        topic = "Общая тема"
        topic_match = re.search(r"Тема[:\s]+([^\n]+)|Раздел[:\s]+([^\n]+)", text, re.IGNORECASE)
        if topic_match:
            topic = (topic_match.group(1) or topic_match.group(2)).strip()
        
        created = 0
        for task in tasks:
            task_data = {
                **task,
                "exam_type": "ОГЭ",
                "topic": topic,
            }
            attachments = task_files_map.get(task["task_number"], [])
            if create_task_via_api(task_data, attachments if attachments else None):
                created += 1
        
        print(f"   Создано задач: {created}/{len(tasks)}")
    else:
        print(f"\n2. Файл Зорина не найден: {zorina_pdf}")
    
    # Обрабатываем Крылов (ЕГЭ)
    if krylov_pdf.exists():
        print("\n3. Обработка книги Крылов (ЕГЭ)...")
        text = extract_text_from_pdf(str(krylov_pdf))
        tasks = parse_tasks_from_text(text, "ЕГЭ")
        print(f"   Найдено задач: {len(tasks)}")
        
        # Группируем по вариантам если возможно
        variant_tasks = {}
        for task in tasks:
            # Пытаемся найти вариант в тексте перед заданием
            variant = None
            variant_match = re.search(r"Вариант\s+(\d+)|Вар\.\s+(\d+)", text[:text.find(f"Задание {task['task_number']}")], re.IGNORECASE)
            if variant_match:
                variant = int(variant_match.group(1) or variant_match.group(2))
            
            if variant:
                if variant not in variant_tasks:
                    variant_tasks[variant] = []
                variant_tasks[variant].append(task)
            else:
                # Если вариант не найден, используем общую тему
                task_data = {
                    **task,
                    "exam_type": "ЕГЭ",
                    "topic": "Общая тема",
                }
                attachments = task_files_map.get(task["task_number"], [])
                create_task_via_api(task_data, attachments if attachments else None)
        
        # Создаем задачи с вариантами
        created = 0
        for variant, variant_task_list in variant_tasks.items():
            for task in variant_task_list:
                task_data = {
                    **task,
                    "exam_type": "ЕГЭ",
                    "topic": f"Вариант {variant}",
                }
                attachments = task_files_map.get(task["task_number"], [])
                if create_task_via_api(task_data, attachments if attachments else None):
                    created += 1
        
        print(f"   Создано задач: {created}/{len(tasks)}")
    else:
        print(f"\n3. Файл Крылов не найден: {krylov_pdf}")
    
    print("\n" + "=" * 60)
    print("Импорт завершен!")
    print("=" * 60)


if __name__ == "__main__":
    main()

