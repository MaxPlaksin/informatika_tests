#!/usr/bin/env python3
"""
Скрипт для загрузки задач из JSON файла через API.
"""

import json
import requests
from pathlib import Path
from typing import List, Dict

API_BASE_URL = "http://localhost:8000/api/v1"


def load_tasks_from_json(json_path: str) -> List[Dict]:
    """Загружает задачи из JSON файла."""
    with open(json_path, 'r', encoding='utf-8') as f:
        return json.load(f)


def create_task_via_api(task_data: Dict, attachments: List[Dict] = None) -> bool:
    """Создает задачу через API."""
    try:
        payload = {
            "topic": task_data.get("topic", "Общая тема"),
            "task_number": task_data["task_number"],
            "exam_type": task_data["exam_type"],
            "content": task_data["content"],
            "correct_answer": task_data.get("correct_answer", "Не указан"),
            "attachments": attachments or [],
            "answer_options": [],
        }
        
        response = requests.post(f"{API_BASE_URL}/tasks", json=payload, timeout=10)
        
        if response.status_code in [200, 201]:
            print(f"  ✓ Задача {task_data['task_number']} ({task_data['exam_type']}, {task_data.get('topic', 'Общая тема')})")
            return True
        elif response.status_code == 422:
            print(f"  ✗ Ошибка валидации задачи {task_data['task_number']}: {response.text[:200]}")
            return False
        else:
            print(f"  ✗ Ошибка создания задачи {task_data['task_number']}: {response.status_code} - {response.text[:200]}")
            return False
    except requests.exceptions.ConnectionError:
        print(f"  ✗ Не удалось подключиться к API. Убедитесь, что backend запущен на {API_BASE_URL}")
        return False
    except Exception as e:
        print(f"  ✗ Ошибка при создании задачи {task_data['task_number']}: {e}")
        return False


def main():
    """Основная функция."""
    print("=" * 60)
    print("Загрузка задач из JSON через API")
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
    
    # Загружаем задачи из JSON
    base_dir = Path(__file__).parent
    json_file = base_dir / "parsed_tasks_improved.json"
    
    if not json_file.exists():
        print(f"Файл {json_file} не найден!")
        print("Сначала запустите improved_pdf_parser.py для создания JSON файла")
        return
    
    print(f"\nЗагрузка задач из {json_file}...")
    tasks = load_tasks_from_json(str(json_file))
    print(f"Найдено задач: {len(tasks)}")
    
    # Группируем по темам для лучшей организации
    tasks_by_topic = {}
    for task in tasks:
        topic = task.get("topic", "Общая тема")
        if topic not in tasks_by_topic:
            tasks_by_topic[topic] = []
        tasks_by_topic[topic].append(task)
    
    print(f"Тем: {len(tasks_by_topic)}")
    
    # Создаем задачи
    created = 0
    failed = 0
    
    for topic, topic_tasks in tasks_by_topic.items():
        print(f"\nТема: {topic} ({len(topic_tasks)} задач)")
        for task in topic_tasks:
            if create_task_via_api(task):
                created += 1
            else:
                failed += 1
    
    print(f"\n{'=' * 60}")
    print(f"Загрузка завершена!")
    print(f"Создано: {created}")
    print(f"Ошибок: {failed}")
    print(f"{'=' * 60}")


if __name__ == "__main__":
    main()

