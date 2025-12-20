#!/usr/bin/env python3
"""
Улучшенный парсер PDF для извлечения задач с более гибкими паттернами.
"""

import json
import re
from pathlib import Path
from typing import List, Dict, Optional
import pdfplumber


def extract_text_from_pdf(pdf_path: str, max_pages: Optional[int] = None) -> str:
    """Извлекает весь текст из PDF файла."""
    text = ""
    try:
        print(f"Чтение PDF: {Path(pdf_path).name}")
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            pages_to_read = min(total_pages, max_pages) if max_pages else total_pages
            print(f"  Всего страниц: {total_pages}, обрабатываем: {pages_to_read}")
            
            for i, page in enumerate(pdf.pages[:pages_to_read]):
                if i % 20 == 0 and i > 0:
                    print(f"  Обработано страниц: {i}/{pages_to_read}")
                page_text = page.extract_text()
                if page_text:
                    text += page_text + "\n"
    except Exception as e:
        print(f"Ошибка при чтении PDF {pdf_path}: {e}")
    return text


def find_task_boundaries(text: str) -> List[tuple]:
    """
    Находит границы заданий в тексте.
    Возвращает список (start, end, task_num) для каждого задания.
    """
    boundaries = []
    
    # Более гибкие паттерны для поиска заданий
    patterns = [
        (r"Задание\s+№?\s*(\d+)", "Задание"),
        (r"Задача\s+№?\s*(\d+)", "Задача"),
        (r"№\s*(\d+)\s*[\.\)]", "№"),
        (r"(\d+)\s*[\.\)]\s*[А-Я]", "Нумерованный"),
    ]
    
    all_matches = []
    for pattern, pattern_type in patterns:
        matches = list(re.finditer(pattern, text, re.IGNORECASE | re.MULTILINE))
        for match in matches:
            try:
                task_num = int(match.group(1))
                all_matches.append((match.start(), match.end(), task_num, pattern_type))
            except:
                continue
    
    # Сортируем по позиции
    all_matches.sort(key=lambda x: x[0])
    
    # Удаляем дубликаты (берем первое вхождение каждого номера)
    seen_nums = {}
    for start, end, task_num, pattern_type in all_matches:
        if task_num not in seen_nums:
            seen_nums[task_num] = (start, end, task_num, pattern_type)
        elif start < seen_nums[task_num][0]:
            seen_nums[task_num] = (start, end, task_num, pattern_type)
    
    # Формируем границы
    sorted_tasks = sorted(seen_nums.values(), key=lambda x: x[0])
    
    for i, (start, end, task_num, pattern_type) in enumerate(sorted_tasks):
        if i + 1 < len(sorted_tasks):
            next_start = sorted_tasks[i + 1][0]
        else:
            next_start = len(text)
        
        boundaries.append((start, next_start, task_num))
    
    return boundaries


def extract_answer_from_text(task_text: str) -> Optional[str]:
    """Извлекает ответ из текста задания."""
    answer_patterns = [
        r"Ответ[:\s\.]+([^\n\.]+?)(?:\n|\.|$)",
        r"ответ[:\s\.]+([^\n\.]+?)(?:\n|\.|$)",
        r"ОТВЕТ[:\s\.]+([^\n\.]+?)(?:\n|\.|$)",
        r"Ответ\s*—\s*([^\n]+)",
        r"Ответ:\s*([^\n]+)",
    ]
    
    for pattern in answer_patterns:
        match = re.search(pattern, task_text, re.IGNORECASE)
        if match:
            answer = match.group(1).strip()
            # Очищаем от лишних символов
            answer = re.sub(r'[^\w\s\-.,;:()\[\]\/]', '', answer)
            if len(answer) > 0:
                return answer
    
    # Ищем в последних строках
    lines = task_text.split('\n')
    for line in reversed(lines[-5:]):
        if re.search(r'ответ|answer', line, re.IGNORECASE):
            match = re.search(r'[:\s—]+(.+)', line, re.IGNORECASE)
            if match:
                answer = match.group(1).strip()
                answer = re.sub(r'[^\w\s\-.,;:()\[\]\/]', '', answer)
                if len(answer) > 0:
                    return answer
    
    return None


def parse_tasks_improved(text: str, exam_type: str = "ОГЭ") -> List[Dict]:
    """Улучшенный парсинг задач."""
    tasks = []
    
    boundaries = find_task_boundaries(text)
    print(f"  Найдено границ заданий: {len(boundaries)}")
    
    for start, end, task_num in boundaries:
        task_text = text[start:end].strip()
        
        # Убираем заголовок задания
        task_text = re.sub(r'^Задание\s+№?\s*\d+[\.\)\s]*', '', task_text, flags=re.IGNORECASE)
        task_text = re.sub(r'^Задача\s+№?\s*\d+[\.\)\s]*', '', task_text, flags=re.IGNORECASE)
        task_text = task_text.strip()
        
        # Очищаем от лишних пробелов
        task_text = re.sub(r'\n{3,}', '\n\n', task_text)
        task_text = re.sub(r' {2,}', ' ', task_text)
        
        # Извлекаем ответ
        answer = extract_answer_from_text(task_text)
        
        # Убираем ответ из текста задания
        if answer:
            for pattern in [
                r"Ответ[:\s\.]+[^\n\.]+",
                r"ответ[:\s\.]+[^\n\.]+",
                r"ОТВЕТ[:\s\.]+[^\n\.]+",
            ]:
                task_text = re.sub(pattern, "", task_text, flags=re.IGNORECASE)
        
        task_text = task_text.strip()
        
        # Минимальная длина
        if len(task_text) > 30:
            tasks.append({
                "task_number": task_num,
                "content": task_text,
                "correct_answer": answer or "Не указан",
            })
    
    return tasks


def main():
    """Основная функция."""
    print("=" * 60)
    print("Улучшенный парсинг PDF файлов")
    print("=" * 60)
    
    base_dir = Path(__file__).parent.parent
    zorina_pdf = base_dir / "Зорина Е.М. - ОГЭ 2016. Информатика. Тематические тренировочные задания - 9 класс [2015].pdf"
    krylov_pdf = base_dir / "Крылов С.С. - ЕГЭ-2024. Информатика. Типовые экзаменационные варианты. 20 вариантов - 2023.pdf"
    
    all_tasks = []
    
    # Обрабатываем Зорина (ОГЭ) - сначала пробуем первые 50 страниц для теста
    if zorina_pdf.exists():
        print("\n1. Обработка книги Зорина (ОГЭ)...")
        text = extract_text_from_pdf(str(zorina_pdf), max_pages=50)  # Тест на первых 50 страницах
        tasks = parse_tasks_improved(text, "ОГЭ")
        print(f"   Найдено задач: {len(tasks)}")
        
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
        
        # Если нашли задачи, обрабатываем весь файл
        if tasks:
            print("   Обрабатываем весь файл...")
            full_text = extract_text_from_pdf(str(zorina_pdf))
            full_tasks = parse_tasks_improved(full_text, "ОГЭ")
            print(f"   Всего найдено задач: {len(full_tasks)}")
            
            all_tasks = [t for t in all_tasks if t["exam_type"] != "ОГЭ"]  # Удаляем тестовые
            for task in full_tasks:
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
        text = extract_text_from_pdf(str(krylov_pdf), max_pages=50)  # Тест
        tasks = parse_tasks_improved(text, "ЕГЭ")
        print(f"   Найдено задач (тест): {len(tasks)}")
        
        if tasks:
            print("   Обрабатываем весь файл...")
            full_text = extract_text_from_pdf(str(krylov_pdf))
            full_tasks = parse_tasks_improved(full_text, "ЕГЭ")
            print(f"   Всего найдено задач: {len(full_tasks)}")
            
            # Пытаемся определить варианты
            variant_pattern = r"Вариант\s+(\d+)|Вар\.\s+(\d+)"
            variant_matches = list(re.finditer(variant_pattern, full_text, re.IGNORECASE))
            
            for task in full_tasks:
                # Ищем вариант для этого задания
                task_pos = full_text.find(f"Задание {task['task_number']}")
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
    output_file = base_dir / "backend" / "parsed_tasks_improved.json"
    with open(output_file, 'w', encoding='utf-8') as f:
        json.dump(all_tasks, f, ensure_ascii=False, indent=2)
    
    print(f"\n{'=' * 60}")
    print(f"Всего задач извлечено: {len(all_tasks)}")
    print(f"Результат сохранен в: {output_file}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()

