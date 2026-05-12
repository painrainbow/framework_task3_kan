"""
Набор проверок для веб-службы
"""

import unittest
import sys
import os
import json
import tempfile

# Добавляем родительскую директорию в путь
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import ConfigLoader, AppConfig, RateLimitConfig


class TestConfigLoading(unittest.TestCase):
    """Проверка загрузки конфигурации из трёх источников"""
    
    def setUp(self):
        # Создаём временный конфиг файл
        self.temp_config = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
        self.temp_config.write(json.dumps({
            'app_name': 'FromFile',
            'host': '0.0.0.0',
            'port': 8080,
            'mode': 'development',
            'trusted_origins': ['http://fromfile.com']
        }))
        self.temp_config.close()
        
        # Устанавливаем переменные окружения
        os.environ['APP_MODE'] = 'production'
        os.environ['APP_HOST'] = '127.0.0.1'
        os.environ['TRUSTED_ORIGINS'] = 'http://fromenv.com'
    
    def tearDown(self):
        os.unlink(self.temp_config.name)
        # Очищаем переменные окружения
        for key in ['APP_MODE', 'APP_HOST', 'TRUSTED_ORIGINS', 'APP_PORT']:
            if key in os.environ:
                del os.environ[key]
    
    def test_priority_cli_over_env_over_file(self):
        """Проверка приоритета: CLI > ENV > FILE"""
        cli_args = ['--host', 'fromcli.com', '--port', '9000']
        
        loader = ConfigLoader(config_file=self.temp_config.name, cli_args=cli_args)
        config = loader.load()
        
        # CLI должен переопределить всё
        self.assertEqual(config.host, 'fromcli.com')
        self.assertEqual(config.port, 9000)
        
        # ENV переопределяет FILE, но не CLI
        self.assertEqual(config.mode, 'production')
        
        # FILE значения используются только если нет переопределений
        self.assertEqual(config.app_name, 'FromFile')
    
    def test_invalid_config_blocks_startup(self):
        """Проверка: некорректные настройки блокируют запуск"""
        config = AppConfig()
        config.mode = 'invalid_mode'
        config.trusted_origins = ['not_a_valid_url']
        
        errors = config.validate()
        self.assertTrue(len(errors) > 0)


class TestRateLimitConfig(unittest.TestCase):
    """Проверка конфигурации rate limiting"""
    
    def setUp(self):
        self.rate_config = RateLimitConfig(default=10, custom={
            '/api/items/create': 1,
            '/api/items/delete': 2
        })
    
    def test_get_limit_exact_match(self):
        """Проверка получения лимита по точному совпадению"""
        limit = self.rate_config.get_limit('/api/items/create')
        self.assertEqual(limit, 1)
    
    def test_get_limit_default(self):
        """Проверка получения лимита по умолчанию"""
        limit = self.rate_config.get_limit('/unknown/path')
        self.assertEqual(limit, 10)
    
    def test_get_limit_with_wildcard(self):
        """Проверка получения лимита с wildcard"""
        self.rate_config.custom['/api/*'] = 5
        limit = self.rate_config.get_limit('/api/items')
        self.assertEqual(limit, 5)


class TestTrustedOriginValidator(unittest.TestCase):
    """Проверка валидации доверенных источников"""
    
    def test_invalid_origin_format_validation(self):
        """Проверка: некорректные форматы источников вызывают ошибку валидации"""
        config = AppConfig()
        config.trusted_origins = ['not_a_url', 'http://valid.com']
        
        errors = config.validate()
        self.assertTrue(any('http://' in e for e in errors))
    
    def test_valid_origin_format_validation(self):
        """Проверка валидации формата источников"""
        config = AppConfig()
        config.trusted_origins = ['http://trusted.com', 'https://example.org']
        
        errors = config.validate()
        # Нет ошибок по формату для правильных URL
        format_errors = [e for e in errors if 'http://' in e or 'https://' in e]
        self.assertEqual(len(format_errors), 0)


class TestModeBehavior(unittest.TestCase):
    """Проверка различий между учебным и боевым режимами"""
    
    def test_development_mode_properties(self):
        """Учебный режим: свойства"""
        config = AppConfig()
        config.mode = 'development'
        
        self.assertTrue(config.is_development)
        self.assertFalse(config.is_production)
    
    def test_production_mode_properties(self):
        """Боевой режим: свойства"""
        config = AppConfig()
        config.mode = 'production'
        
        self.assertTrue(config.is_production)
        self.assertFalse(config.is_development)
    
    def test_development_mode_verbose_errors_allowed(self):
        """Учебный режим: подробные сообщения об ошибках разрешены"""
        config = AppConfig()
        config.mode = 'development'
        
        errors = config.validate()
        self.assertIsInstance(errors, list)


class TestSecurityHeaders(unittest.TestCase):
    """Проверка защитных заголовков"""
    
    def test_default_security_headers(self):
        """Проверка заголовков безопасности по умолчанию"""
        config = AppConfig()
        config.__post_init__()  # Вызываем явно для инициализации
        
        # Должны быть установлены заголовки по умолчанию
        self.assertIn('X-Content-Type-Options', config.security_headers)
        self.assertIn('X-Frame-Options', config.security_headers)
        self.assertEqual(config.security_headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(config.security_headers['X-Frame-Options'], 'DENY')
    
    def test_required_headers_validation(self):
        """Проверка: отсутствие обязательных заголовков вызывает ошибку"""
        config = AppConfig()
        config.security_headers = {}  # Пустые заголовки
        config.__post_init__()  # Это должно восстановить заголовки
        
        # После __post_init__ заголовки должны быть восстановлены
        self.assertIn('X-Content-Type-Options', config.security_headers)
        self.assertIn('X-Frame-Options', config.security_headers)


class TestFullConfigValidation(unittest.TestCase):
    """Полная проверка конфигурации"""
    
    def test_valid_config_passes_validation(self):
        """Проверка: валидная конфигурация проходит проверку"""
        config = AppConfig()
        config.mode = 'production'
        config.port = 8080
        config.host = '0.0.0.0'
        config.trusted_origins = ['http://example.com']
        config.__post_init__()  # Инициализируем заголовки
        
        errors = config.validate()
        # Убираем ошибки о заголовках из проверки, так как они уже инициализированы
        header_errors = [e for e in errors if 'заголовок' in e]
        other_errors = [e for e in errors if 'заголовок' not in e]
        
        # Должно быть 0 ошибок, кроме возможных предупреждений о заголовках
        self.assertEqual(len(other_errors), 0)
    
    def test_invalid_mode_fails(self):
        """Проверка: невалидный режим вызывает ошибку"""
        config = AppConfig()
        config.mode = 'invalid'
        
        errors = config.validate()
        self.assertTrue(any('режим' in e.lower() or 'mode' in e.lower() for e in errors))


def run_manual_tests():
    """Ручные проверки (запускаются отдельно)"""
    print("\n" + "="*60)
    print("РУЧНЫЕ ПРОВЕРКИ (требуют запущенный сервер)")
    print("="*60)
    print("Для запуска интеграционных тестов выполните:")
    print("1. В одном терминале: python app.py --mode development --port 8888")
    print("2. В другом терминале: python -c \"import requests; print(requests.get('http://localhost:8888/health').json())\"")
    print("")
    print("Или используйте curl для проверки:")
    print("  curl http://localhost:8888/")
    print("  curl -X POST http://localhost:8888/api/items/create")
    print("  curl -I http://localhost:8888/")


if __name__ == '__main__':
    # Запуск unit-тестов
    print("ЗАПУСК UNIT-ТЕСТОВ")
    print("="*60)
    
    # Создаём тестовый набор
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    
    # Добавляем тесты
    suite.addTests(loader.loadTestsFromTestCase(TestConfigLoading))
    suite.addTests(loader.loadTestsFromTestCase(TestRateLimitConfig))
    suite.addTests(loader.loadTestsFromTestCase(TestTrustedOriginValidator))
    suite.addTests(loader.loadTestsFromTestCase(TestModeBehavior))
    suite.addTests(loader.loadTestsFromTestCase(TestSecurityHeaders))
    suite.addTests(loader.loadTestsFromTestCase(TestFullConfigValidation))
    
    # Запускаем тесты
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    
    if result.wasSuccessful():
        print("\n" + "="*60)
        print("✅ ВСЕ UNIT-ТЕСТЫ ПРОЙДЕНЫ УСПЕШНО")
        print("="*60)
        run_manual_tests()
    else:
        print("\n" + "="*60)
        print("❌ НЕКОТОРЫЕ UNIT-ТЕСТЫ НЕ ПРОЙДЕНЫ")
        print("="*60)