"""
Основное приложение Flask с защитой и конфигурацией.
"""

import sys
from flask import Flask, jsonify, request, g

from config import ConfigLoader, AppConfig
from middleware import (
    RateLimiter, 
    TrustedOriginValidator,
    rate_limit_middleware,
    trusted_origin_middleware,
    add_security_headers
)


# Глобальные объекты (инициализируются после загрузки конфига)
app = None
config = None
rate_limiter = None
origin_validator = None


def create_app(app_config: AppConfig) -> Flask:
    """Создание и настройка приложения Flask"""
    global config, rate_limiter, origin_validator
    
    config = app_config
    rate_limiter = RateLimiter(config)
    origin_validator = TrustedOriginValidator(config)
    
    flask_app = Flask(__name__)
    flask_app.config['APP_CONFIG'] = config
    
    # Регистрация middleware для всех ответов
    flask_app.after_request(add_security_headers)
    
    # Регистрация маршрутов
    register_routes(flask_app)
    
    return flask_app


def register_routes(flask_app: Flask):
    """Регистрация всех маршрутов"""
    
    @flask_app.route('/')
    @trusted_origin_middleware(origin_validator)
    @rate_limit_middleware(rate_limiter)
    def index():
        """Главная страница"""
        return jsonify({
            'app': config.app_name,
            'mode': config.mode,
            'status': 'running',
            'rate_limit': {
                'limit': getattr(g, 'rate_limit_limit', 'N/A'),
                'remaining': getattr(g, 'rate_limit_remaining', 'N/A'),
                'window_seconds': 60
            }
        })
    
    @flask_app.route('/health')
    @rate_limit_middleware(rate_limiter)
    def health():
        """Проверка здоровья"""
        return jsonify({
            'status': 'healthy',
            'mode': config.mode,
            'trusted_origins_count': len(config.trusted_origins)
        })
    
    @flask_app.route('/api/items', methods=['GET'])
    @trusted_origin_middleware(origin_validator)
    @rate_limit_middleware(rate_limiter)
    def get_items():
        """Получение списка элементов (высокий лимит)"""
        items = ['item1', 'item2', 'item3']
        return jsonify({
            'items': items,
            'count': len(items),
            'rate_limit_remaining': getattr(g, 'rate_limit_remaining', 'N/A')
        })
    
    @flask_app.route('/api/items/create', methods=['POST'])
    @trusted_origin_middleware(origin_validator)
    @rate_limit_middleware(rate_limiter)
    def create_item():
        """Создание элемента (низкий лимит)"""
        data = request.get_json() or {}
        item_name = data.get('name', 'new_item')
        
        return jsonify({
            'status': 'created',
            'item': item_name,
            'message': f'Элемент {item_name} создан',
            'rate_limit_remaining': getattr(g, 'rate_limit_remaining', 'N/A')
        }), 201
    
    @flask_app.route('/api/items/delete', methods=['DELETE'])
    @trusted_origin_middleware(origin_validator)
    @rate_limit_middleware(rate_limiter)
    def delete_item():
        """Удаление элемента (очень низкий лимит)"""
        item_id = request.args.get('id', 'unknown')
        
        return jsonify({
            'status': 'deleted',
            'item_id': item_id,
            'message': f'Элемент {item_id} удалён',
            'rate_limit_remaining': getattr(g, 'rate_limit_remaining', 'N/A')
        })
    
    @flask_app.route('/api/info')
    @trusted_origin_middleware(origin_validator)
    @rate_limit_middleware(rate_limiter)
    def info():
        """Информация о конфигурации (только для учебного режима)"""
        if config.is_development:
            return jsonify({
                'mode': config.mode,
                'trusted_origins': config.trusted_origins,
                'rate_limits': {
                    'default': config.rate_limits.default,
                    'custom': config.rate_limits.custom
                },
                'security_headers': config.security_headers
            })
        else:
            return jsonify({
                'mode': config.mode,
                'message': 'Детальная информация недоступна в production режиме'
            })
    
    @flask_app.errorhandler(404)
    def not_found(error):
        if config.is_development:
            return jsonify({'error': 'Not Found', 'path': request.path}), 404
        return jsonify({'error': 'Not Found'}), 404
    
    @flask_app.errorhandler(500)
    def internal_error(error):
        if config.is_development:
            return jsonify({'error': 'Internal Server Error', 'details': str(error)}), 500
        return jsonify({'error': 'Internal Server Error'}), 500


def main():
    """Главная функция запуска"""
    global app
    
    print("=" * 60)
    print("Загрузка конфигурации...")
    print("=" * 60)
    
    # Загрузка конфигурации
    loader = ConfigLoader(cli_args=sys.argv[1:])
    app_config = loader.load()
    
    # Проверка корректности настроек
    errors = app_config.validate()
    if errors:
        print("\n[ERROR] Обнаружены ошибки в конфигурации:")
        for error in errors:
            print(f"  - {error}")
        print("\nЗапуск приложения НЕВОЗМОЖЕН. Исправьте настройки.")
        sys.exit(1)
    
    print("\n[OK] Конфигурация загружена и проверена успешно")
    print(f"  Режим: {app_config.mode}")
    print(f"  Хост: {app_config.host}:{app_config.port}")
    print(f"  Доверенных источников: {len(app_config.trusted_origins)}")
    print(f"  Rate limit по умолчанию: {app_config.rate_limits.default} запросов/мин")
    print(f"  Кастомные rate limits: {app_config.rate_limits.custom}")
    
    # Создание приложения
    app = create_app(app_config)
    
    print("\n" + "=" * 60)
    print(f"Запуск веб-службы в {app_config.mode.upper()} режиме")
    print("=" * 60)
    
    # Запуск
    app.run(
        host=app_config.host,
        port=app_config.port,
        debug=app_config.debug and app_config.is_development
    )


if __name__ == '__main__':
    main()
    