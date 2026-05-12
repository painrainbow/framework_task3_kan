#!/bin/bash
# Инструкция по запуску веб-службы

echo "============================================================"
echo "Задание №3: Настройки запуска и базовая защита веб службы"
echo "============================================================"

# Установка зависимостей
echo "1. Установка зависимостей..."
pip install -r requirements.txt

# Создание файлов конфигурации из примеров
if [ ! -f config.json ]; then
    cp config.example.json config.json
    echo "Создан config.json из примера"
fi

if [ ! -f .env ]; then
    cp .env.example .env
    echo "Создан .env из примера"
fi

echo ""
echo "============================================================"
echo "ЗАПУСК В РАЗЛИЧНЫХ РЕЖИМАХ"
echo "============================================================"

echo ""
echo "▶ Режим 1: Учебный (development) - подробные логи, мягкие ограничения"
echo "  python app.py --mode development --port 5000"
echo ""

echo "▶ Режим 2: Боевой (production) - строгие ограничения, минимум информации"
echo "  python app.py --mode production --port 8080"
echo ""

echo "▶ С переопределением через аргументы CLI (высший приоритет):"
echo "  python app.py --host 0.0.0.0 --port 9000 --mode production"
echo ""

echo "▶ С указанием другого файла конфигурации:"
echo "  python app.py --config myconfig.json"
echo ""

echo "============================================================"
echo "ЗАПУСК ПРОВЕРОК"
echo "============================================================"
echo ""
echo "Для запуска всех проверок выполните:"
echo "  python run_tests.py"
echo ""
echo "Или вручную:"
echo "  python tests/test_app.py"
echo ""

echo "============================================================"
echo "ПРИМЕРЫ ЗАПРОСОВ ДЛЯ ПРОВЕРКИ"
echo "============================================================"
echo ""
echo "1. Проверка работы:"
echo "   curl http://localhost:5000/health"
echo ""
echo "2. Проверка rate limiting (быстро несколько раз):"
echo "   for i in {1..40}; do curl -s http://localhost:5000/ | grep -c rate_limit; done"
echo ""
echo "3. Проверка с недоверенного источника (должен быть 403):"
echo "   curl -H 'Origin: http://evil.com' http://localhost:5000/"
echo ""
echo "4. Проверка разных лимитов:"
echo "   curl -X POST http://localhost:5000/api/items/create -H 'Content-Type: application/json' -d '{\"name\":\"test\"}'"
echo "   # Повторите 2 раза - второй должен вернуть 429"
echo ""
echo "5. Просмотр защитных заголовков:"
echo "   curl -I http://localhost:5000/"
echo ""

# Запрос на запуск
read -p "Запустить сервер в учебном режиме? (y/n): " -n 1 -r
echo
if [[ $REPLY =~ ^[Yy]$ ]]; then
    python app.py --mode development --port 5000
fi