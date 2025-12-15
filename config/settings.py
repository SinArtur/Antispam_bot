"""Конфигурация бота через переменные окружения."""
import os
from typing import List
from dotenv import load_dotenv

# Загружаем переменные окружения
load_dotenv()


class Settings:
    """Класс для хранения настроек бота."""
    
    # Токен бота (обязательный)
    BOT_TOKEN: str = os.getenv("BOT_TOKEN", "")
    
    # ID администраторов (опционально)
    ADMIN_IDS: List[int] = [
        int(admin_id.strip())
        for admin_id in os.getenv("ADMIN_IDS", "").split(",")
        if admin_id.strip().isdigit()
    ]
    
    # Максимальное количество повторений подряд (по умолчанию 2)
    MAX_CONSECUTIVE_DUPLICATES: int = int(os.getenv("MAX_CONSECUTIVE_DUPLICATES", "2"))
    
    # Задержка перед удалением в секундах (по умолчанию 1)
    DELETION_DELAY: float = float(os.getenv("DELETION_DELAY", "1"))
    
    # Уровень логирования
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO")
    
    # Интервал очистки истории в секундах (по умолчанию 10 минут)
    HISTORY_CLEANUP_INTERVAL: int = int(os.getenv("HISTORY_CLEANUP_INTERVAL", "600"))
    
    # Время хранения истории сообщений в секундах (10 минут)
    MESSAGE_HISTORY_TTL: int = 600
    
    @classmethod
    def validate(cls) -> bool:
        """Проверяет, что все обязательные настройки заданы."""
        if not cls.BOT_TOKEN:
            raise ValueError("BOT_TOKEN не установлен в переменных окружения!")
        return True


# Создаем экземпляр настроек
settings = Settings()

