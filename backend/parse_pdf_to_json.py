#!/usr/bin/env python3
"""
Скрипт для парсинга PDF файлов и сохранения задач в JSON.
Результат можно будет загрузить через админку или импортировать позже.
"""

import json
import re
from pathlib import Path
from typing import List, Dict
import pdfplumber


def extract_text_from_pdf(pdf_path: str) -> str:
    """Извлекает весь текст из PDF файла."""
    text = ""
    try:
        print(f"Чтение PDF: {pdf_path}")
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            print(f"  Всего страниц: {total_pages}")
            for i, page in enumerate(pdf.pages):
                if i % 10 == 0:
                    print(f"  Обработано страниц: {i}/{total_pages}")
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
    
    # Паттерн для поиска заданий
    task_patterns = [
        r"Задание\s+(\d+)",
        r"Задача\s+(\d+)",
        r"№\s*(\d+)",
    ]
    
    all_matches = []
    for pattern in task_patterns:
        matches = list(re.finditer(pattern, text, re.IGNORECASE))
        all_matches.extend([(m, pattern) for m in matches])
    
    # Сортируем по позиции в тексте
    all_matches.sort(key=lambda x: x[0].start())
    
    print(f"  Найдено упоминаний заданий: {len(all_matches)}")
    
    for i, (match, pattern) in enumerate(all_matches):
        task_num = int(match.group(1))
        start_pos = match.end()
        
        # Ищем конец текущего задания
        if i + 1 < len(all_matches):
            end_pos = all_matches[i + 1][0].start()
        else:
            end_pos = len(text)
        
        task_text = text[start_pos:end_pos].strip()
        
        # Очищаем от лишних пробелов
        task_text = re.sub(r'\n{3,}', '\n\n', task_text)
        task_text = re.sub(r' +', ' ', task_text)
        
        # Ищем ответ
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
                task_text = task_text[:answer_pos].strip()
                break
        
        # Если ответ не найден, ищем в последних строках
        if not answer:
            lines = task_text.split('\n')
            for line in reversed(lines[-3:]):
                if re.search(r'ответ|answer', line, re.IGNORECASE):
                    answer_match = re.search(r'[:\s]+(.+)', line, re.IGNORECASE)
                    if answer_match:
                        answer = answer_match.group(1).strip()
                        break
        
        # Минимальная длина текста задачи
        if len(task_text) > 20:
            tasks.append({
                "task_number": task_num,
                "content": task_text,
                "correct_answer": answer or "Не указан",
            })
    
    # Удаляем дубликаты по номеру задания
    seen = set()
    unique_tasks = []
    for task in tasks:
        key = task["task_number"]
        if key not in seen:
            seen.add(key)
            unique_tasks.append(task)
    
    return unique_tasks


def main():
    """Основная функция."""
    print("=" * 60)
    print("Парсинг PDF файлов и сохранение в JSON")
    print("=" * 60)
    
    base_dir = Path(__file__).parent.parent
    zorina_pdf = base_dir / "Зорина Е.М. - ОГЭ 2016. Информатика. Тематические тренировочные задания - 9 класс [2015].pdf"
    krylov_pdf = base_dir / "Крылов С.С. - ЕГЭ-2024. Информатика. Типовые экзаменационные варианты. 20 вариантов - 2023.pdf"
    
    all_tasks = []
    
    # Обрабатываем Зорина (ОГЭ)
    if zorina_pdf.exists():
        print("\n1. Обработка книги Зорина (ОГЭ)...")
        text = extract_text_from_pdf(str(zorina_pdf))
        tasks = parse_tasks_from_text(text, "ОГЭ")
        print(f"   Найдено уникальных задач: {len(tasks)}")
        
        # Определяем тему
        topic = "Общая тема"
        topic_match = re.search(r"Тема[:\s]+([^\n]+)|Раздел[:\s]+([^\n]+)", text, re.IGNORECASE)
        if topic_match:
            topic = (topic_match.group(1) or topic_match.group(2)).strip()
        
        for task in tasks:
            all_tasks.append({
                **task,
                "exam_type": "ОГЭ",
                "topic": topic,
                "source": "Зорина Е.М. - ОГЭ 2016",
            })
    else:
        print(f"\n1. Файл Зорина не найден: {zorina_pdf}")
    
    # Обрабатываем Крылов (ЕГЭ)
    if krylov_pdf.exists():
        print("\n2. Обработка книги Крылов (ЕГЭ)...")
        text = extract_text_from_pdf(str(krylov_pdf))
        tasks = parse_tasks_from_text(text, "ЕГЭ")
        print(f"   Найдено уникальных задач: {len(tasks)}")
        
        # Пытаемся определить варианты
        variant_pattern = r"Вариант\s+(\d+)|Вар\.\s+(\d+)"
        variant_matches = list(re.finditer(variant_pattern, text, re.IGNORECASE))
        
        for task in tasks:
            # Ищем вариант для этого задания
            task_pos = text.find(f"Задание {task['task_number']}")
            variant = None
            for match in variant_matches:
                if match.start() < task_pos:
                    variant = int(match.group(1) or match.group(2))
            
            topic = f"Вариант {variant}" if variant else "Общая тема"
            
            all_tasks.append({
                **task,
                "exam_type": "ЕГЭ",
                "topic": topic,
                "source": "Крылов С.С. - ЕГЭ-2024",
                "variant": variant,
            })
    else:
        print(f"\n2. Файл Крылов не найден: {krylov_pdf}")
    
    # Сохраняем в JSON
    output_file = base_dir / "backend" / "parsed_tasks.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(all_tasks, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'=' * 60}")
    print(f"Всего задач извлечено: {len(all_tasks)}")
    print(f"Результат сохранен в: {output_file}")
    print(f"{'=' * 60}")
    print("\nСледующие шаги:")
    print("1. Настройте PostgreSQL и создайте базу данных")
    print("2. Запустите backend сервер")
    print("3. Используйте скрипт import_tasks_via_api.py для загрузки задач")
    print("   или загрузите вручную через админку")


if __name__ == "__main__":
    main()

