"""
Промежуточные слои для защиты веб-службы:
- Проверка доверенных источников (Origin / Referer)
- Ограничение частоты запросов (rate limiting)
- Добавление защитных заголовков
"""

import time
from collections import defaultdict
from functools import wraps
from typing import Dict, Tuple, Optional
from flask import request, jsonify, g

from config import AppConfig


class RateLimiter:
    """
    Реализация ограничения частоты запросов.
    Использует скользящее окно в 60 секунд.
    """
    
    def __init__(self, config: AppConfig):
        self.config = config
        # Структура: {key: [(timestamp, count)]}
        self.requests: Dict[str, list] = defaultdict(list)
        self.window_size = 60  # 60 секунд
    
    def _get_client_key(self) -> str:
        """Получить уникальный ключ клиента (IP + User-Agent для учебного режима)"""
        client_ip = request.remote_addr or 'unknown'
        if self.config.is_development:
            # В учебном режиме учитываем User-Agent для мягкости
            user_agent = request.headers.get('User-Agent', 'unknown')[:50]
            return f"{client_ip}:{user_agent}"
        return client_ip
    
    def _clean_old_requests(self, key: str, current_time: float):
        """Очистить устаревшие запросы"""
        if key in self.requests:
            self.requests[key] = [
                ts for ts in self.requests[key] 
                if current_time - ts < self.window_size
            ]
    
    def is_allowed(self, path: str) -> Tuple[bool, int, int]:
        """
        Проверить, разрешён ли запрос.
        Возвращает: (разрешено, лимит, осталось)
        """
        key = self._get_client_key()
        current_time = time.time()
        
        # Очистка старых записей
        self._clean_old_requests(key, current_time)
        
        # Получение лимита для пути
        limit = self.config.rate_limits.get_limit(path)
        
        # Текущее количество запросов за окно
        current_count = len(self.requests[key])
        remaining = max(0, limit - current_count - 1)
        
        if current_count >= limit:
            return False, limit, 0
        
        return True, limit, remaining
    
    def record_request(self, path: str):
        """Записать факт запроса"""
        key = self._get_client_key()
        current_time = time.time()
        self.requests[key].append(current_time)
    
    def get_remaining(self, path: str) -> int:
        """Получить оставшееся количество разрешённых запросов"""
        key = self._get_client_key()
        current_time = time.time()
        self._clean_old_requests(key, current_time)
        limit = self.config.rate_limits.get_limit(path)
        current_count = len(self.requests[key])
        return max(0, limit - current_count)


class TrustedOriginValidator:
    """Проверка доверенных источников запросов"""
    
    def __init__(self, config: AppConfig):
        self.config = config
        self.trusted_origins = set(config.trusted_origins)
    
    def is_trusted(self) -> Tuple[bool, str]:
        """
        Проверка, является ли источник запроса доверенным.
        Возвращает: (доверен, причина)
        """
        # В учебном режиме только предупреждаем, не блокируем
        if self.config.is_development and not self.trusted_origins:
            return True, "Учебный режим: нет ограничений по источникам"
        
        # Получаем Origin или Referer
        origin = request.headers.get('Origin')
        referer = request.headers.get('Referer')
        
        # Для API запросов (без Origin/Referer) - пропускаем, но логируем
        if not origin and not referer:
            if self.config.is_production:
                return False, "Запрос не содержит Origin или Referer заголовков"
            return True, "Учебный режим: отсутствие заголовков разрешено"
        
        # Проверяем Origin
        if origin:
            # Нормализуем URL (убираем trailing slash)
            origin_normalized = origin.rstrip('/')
            for trusted in self.trusted_origins:
                if origin_normalized == trusted.rstrip('/'):
                    return True, f"Origin {origin} доверенный"
            return False, f"Origin {origin} не в списке доверенных"
        
        # Проверяем Referer
        if referer:
            # Извлекаем базовый URL из referer
            from urllib.parse import urlparse
            parsed = urlparse(referer)
            referer_base = f"{parsed.scheme}://{parsed.netloc}"
            for trusted in self.trusted_origins:
                if referer_base == trusted.rstrip('/'):
                    return True, f"Referer {referer} доверенный"
            return False, f"Referer {referer} не в списке доверенных"
        
        return False, "Не удалось определить источник запроса"


def add_security_headers(response):
    """Добавить защитные заголовки к ответу"""
    from flask import current_app
    
    config = current_app.config.get('APP_CONFIG')
    if config and config.security_headers:
        for header, value in config.security_headers.items():
            response.headers[header] = value
    
    # Дополнительные заголовки
    response.headers['X-RateLimit-Window'] = '60'
    
    return response


def rate_limit_middleware(rate_limiter: RateLimiter):
    """Декоратор для ограничения частоты запросов"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            path = request.path
            
            allowed, limit, remaining = rate_limiter.is_allowed(path)
            
            if not allowed:
                from flask import jsonify, make_response
                config = rate_limiter.config
                
                response_data = {
                    'error': 'Too Many Requests',
                    'message': f'Превышен лимит запросов: {limit} в минуту',
                    'retry_after': 60
                }
                
                # В учебном режиме добавляем больше информации
                if config.is_development:
                    response_data['client_key'] = rate_limiter._get_client_key()
                    response_data['limit'] = limit
                
                response = make_response(jsonify(response_data), 429)
                response.headers['X-RateLimit-Limit'] = str(limit)
                response.headers['X-RateLimit-Remaining'] = '0'
                response.headers['Retry-After'] = '60'
                return response
            
            # Записываем запрос и добавляем заголовки
            rate_limiter.record_request(path)
            
            # Сохраняем информацию о лимитах в g для использования в ответе
            g.rate_limit_limit = limit
            g.rate_limit_remaining = remaining
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator


def trusted_origin_middleware(validator: TrustedOriginValidator):
    """Декоратор для проверки доверенных источников"""
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            trusted, reason = validator.is_trusted()
            
            if not trusted:
                from flask import jsonify, make_response
                config = validator.config
                
                response_data = {
                    'error': 'Forbidden',
                    'message': 'Запрос с недоверенного источника'
                }
                
                # В учебном режиме добавляем причину
                if config.is_development:
                    response_data['reason'] = reason
                
                response = make_response(jsonify(response_data), 403)
                return response
            
            # В учебном режиме логируем предупреждение
            if validator.config.is_development and not trusted:
                print(f"[WARN] {reason}")
            
            return f(*args, **kwargs)
        return decorated_function
    return decorator