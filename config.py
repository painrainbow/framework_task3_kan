"""
Модуль конфигурации с чтением из трёх источников:
1. Файл настроек (JSON)
2. Переменные окружения (.env, os.environ)
3. Аргументы командной строки

Приоритет: аргументы CLI > переменные окружения > файл настроек
"""

import json
import os
import sys
import argparse
from typing import Any, Dict, List, Optional
from dataclasses import dataclass, field


@dataclass
class RateLimitConfig:
    """Конфигурация ограничений частоты запросов"""
    default: int = 30
    custom: Dict[str, int] = field(default_factory=dict)

    def get_limit(self, path: str) -> int:
        """Получить лимит для конкретного пути"""
        # Точное совпадение
        if path in self.custom:
            return self.custom[path]
        # Поиск по префиксу (например /api/items/*)
        for key, value in self.custom.items():
            if key.endswith('*') and path.startswith(key[:-1]):
                return value
        return self.default


@dataclass
class AppConfig:
    """Основная конфигурация приложения"""
    app_name: str = "Task3 Framework"
    host: str = "0.0.0.0"
    port: int = 5000
    debug: bool = False
    mode: str = "production"  # development / production
    trusted_origins: List[str] = field(default_factory=list)
    rate_limits: RateLimitConfig = field(default_factory=RateLimitConfig)
    security_headers: Dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self):
        """Инициализация после создания - гарантируем наличие заголовков"""
        # Если заголовки пустые, устанавливаем значения по умолчанию
        if not self.security_headers:
            self.security_headers = {
                'X-Content-Type-Options': 'nosniff',
                'X-Frame-Options': 'DENY',
                'X-XSS-Protection': '1; mode=block'
            }
        else:
            # Гарантируем наличие обязательных заголовков
            if 'X-Content-Type-Options' not in self.security_headers:
                self.security_headers['X-Content-Type-Options'] = 'nosniff'
            if 'X-Frame-Options' not in self.security_headers:
                self.security_headers['X-Frame-Options'] = 'DENY'
    
    @property
    def is_development(self) -> bool:
        return self.mode == "development"
    
    @property
    def is_production(self) -> bool:
        return self.mode == "production"
    
    def validate(self) -> List[str]:
        """
        Проверка корректности настроек.
        Возвращает список ошибок. Если список пуст - настройки валидны.
        """
        errors = []
        
        # Проверка режима работы
        if self.mode not in ["development", "production"]:
            errors.append(f"Некорректный режим работы: {self.mode}. Допустимые: development, production")
        
        # Проверка порта
        if not (1024 <= self.port <= 65535):
            if self.port != 5000:  # 5000 допустим для разработки
                errors.append(f"Порт {self.port} вне допустимого диапазона (1024-65535)")
        
        # Проверка host
        if not self.host or not isinstance(self.host, str):
            errors.append("Host не может быть пустым")
        
        # Проверка доверенных источников (валидация URL)
        for origin in self.trusted_origins:
            if not origin.startswith(('http://', 'https://')):
                errors.append(f"Некорректный доверенный источник: {origin}. Должен начинаться с http:// или https://")
            if ' ' in origin:
                errors.append(f"Доверенный источник содержит пробел: {origin}")
        
        # Проверка rate limits
        if not isinstance(self.rate_limits.default, int) or self.rate_limits.default < 1:
            errors.append(f"Некорректный default rate limit: {self.rate_limits.default}")
        
        for path, limit in self.rate_limits.custom.items():
            if not isinstance(limit, int) or limit < 1:
                errors.append(f"Некорректный rate limit для {path}: {limit}")
        
        # Проверка security headers (только предупреждение, не блокируем)
        required_headers = ['X-Content-Type-Options', 'X-Frame-Options']
        for header in required_headers:
            if header not in self.security_headers:
                errors.append(f"Отсутствует обязательный заголовок безопасности: {header}")
        
        return errors


class ConfigLoader:
    """Загрузчик конфигурации из трёх источников"""
    
    def __init__(self, config_file: Optional[str] = None, cli_args: Optional[List[str]] = None):
        self.config_file = config_file or "config.json"
        self.cli_args = cli_args or sys.argv[1:]
    
    def load_from_file(self) -> Dict[str, Any]:
        """Загрузка из JSON файла"""
        config = {}
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r', encoding='utf-8') as f:
                    config = json.load(f)
                print(f"[CONFIG] Загружена конфигурация из файла: {self.config_file}")
            except Exception as e:
                print(f"[CONFIG] Ошибка загрузки файла {self.config_file}: {e}")
        else:
            print(f"[CONFIG] Файл конфигурации {self.config_file} не найден, используются значения по умолчанию")
        return config
    
    def load_from_env(self) -> Dict[str, Any]:
        """Загрузка из переменных окружения"""
        try:
            from dotenv import load_dotenv
            load_dotenv()
        except ImportError:
            pass
        
        config = {}
        
        # Основные настройки
        if os.getenv('APP_MODE'):
            config['mode'] = os.getenv('APP_MODE')
        if os.getenv('APP_HOST'):
            config['host'] = os.getenv('APP_HOST')
        if os.getenv('APP_PORT'):
            try:
                config['port'] = int(os.getenv('APP_PORT'))
            except ValueError:
                pass
        if os.getenv('APP_DEBUG'):
            config['debug'] = os.getenv('APP_DEBUG').lower() == 'true'
        if os.getenv('APP_NAME'):
            config['app_name'] = os.getenv('APP_NAME')
        
        # Trusted origins
        if os.getenv('TRUSTED_ORIGINS'):
            config['trusted_origins'] = [o.strip() for o in os.getenv('TRUSTED_ORIGINS').split(',')]
        
        # Rate limits
        rate_limits = {}
        if os.getenv('RATE_LIMIT_DEFAULT'):
            try:
                rate_limits['default'] = int(os.getenv('RATE_LIMIT_DEFAULT'))
            except ValueError:
                pass
        
        # Кастомные rate limits через переменные RATE_LIMIT_PATH_/api/items=60
        for key, value in os.environ.items():
            if key.startswith('RATE_LIMIT_PATH_'):
                path = key.replace('RATE_LIMIT_PATH_', '').replace('_', '/')
                try:
                    rate_limits[path] = int(value)
                except ValueError:
                    pass
        
        if rate_limits:
            config['rate_limits'] = rate_limits
        
        # Security headers из env (JSON строка)
        if os.getenv('SECURITY_HEADERS'):
            try:
                config['security_headers'] = json.loads(os.getenv('SECURITY_HEADERS'))
            except:
                pass
        
        if config:
            print(f"[CONFIG] Загружена конфигурация из переменных окружения")
        return config
    
    def load_from_cli(self) -> Dict[str, Any]:
        """Загрузка из аргументов командной строки"""
        parser = argparse.ArgumentParser(description='Запуск веб-службы')
        parser.add_argument('--host', type=str, help='Хост для запуска')
        parser.add_argument('--port', type=int, help='Порт для запуска')
        parser.add_argument('--mode', type=str, choices=['development', 'production'], help='Режим работы')
        parser.add_argument('--debug', action='store_true', help='Режим отладки')
        parser.add_argument('--config', type=str, help='Путь к файлу конфигурации')
        
        # Парсим только известные аргументы
        args, _ = parser.parse_known_args(self.cli_args)
        
        config = {}
        if args.host:
            config['host'] = args.host
        if args.port:
            config['port'] = args.port
        if args.mode:
            config['mode'] = args.mode
        if args.debug:
            config['debug'] = args.debug
        if args.config:
            self.config_file = args.config
        
        if config:
            print(f"[CONFIG] Загружена конфигурация из аргументов CLI: {config}")
        return config
    
    def load(self) -> AppConfig:
        """
        Загрузка и слияние конфигурации с приоритетом:
        CLI > ENV > FILE
        """
        # Загрузка из файла (низший приоритет)
        file_config = self.load_from_file()
        
        # Загрузка из env (средний приоритет)
        env_config = self.load_from_env()
        
        # Загрузка из CLI (высший приоритет)
        cli_config = self.load_from_cli()
        
        # Слияние (последующие перезаписывают предыдущие)
        merged = {**file_config, **env_config, **cli_config}
        
        # Создание объекта AppConfig
        app_config = AppConfig()
        
        # Базовые поля
        if 'app_name' in merged:
            app_config.app_name = merged['app_name']
        if 'host' in merged:
            app_config.host = merged['host']
        if 'port' in merged:
            app_config.port = merged['port']
        if 'debug' in merged:
            app_config.debug = merged['debug']
        if 'mode' in merged:
            app_config.mode = merged['mode']
        if 'trusted_origins' in merged:
            app_config.trusted_origins = merged['trusted_origins']
        
        # Rate limits
        if 'rate_limits' in merged:
            rl = merged['rate_limits']
            if isinstance(rl, dict):
                if 'default' in rl:
                    app_config.rate_limits.default = rl['default']
                custom = {k: v for k, v in rl.items() if k != 'default'}
                app_config.rate_limits.custom = custom
        
        # Security headers
        if 'security_headers' in merged:
            app_config.security_headers = merged['security_headers']
        
        # Вызов __post_init__ для гарантии заголовков
        app_config.__post_init__()
        
        # Установка trusted_origins по умолчанию для development режима
        if not app_config.trusted_origins:
            if app_config.is_development:
                app_config.trusted_origins = ['http://localhost:5000', 'http://127.0.0.1:5000']
        
        return app_config