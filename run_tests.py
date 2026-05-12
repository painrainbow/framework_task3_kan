#!/usr/bin/env python3
"""
Скрипт для запуска всех проверок
"""

import sys
import os
import subprocess

def run_tests():
    """Запуск всех тестов"""
    print("=" * 70)
    print("ЗАПУСК ПРОВЕРОК ДЛЯ ЗАДАНИЯ №3")
    print("Технологии разработки приложений на базе фреймворков")
    print("=" * 70)
    
    # Запуск тестов
    result = subprocess.run([sys.executable, "tests/test_app.py"], cwd=os.path.dirname(os.path.abspath(__file__)))
    
    if result.returncode == 0:
        print("\n✅ ВСЕ ПРОВЕРКИ УСПЕШНО ЗАВЕРШЕНЫ")
    else:
        print("\n❌ НЕКОТОРЫЕ ПРОВЕРКИ НЕ ПРОЙДЕНЫ")
    
    return result.returncode

if __name__ == "__main__":
    sys.exit(run_tests())