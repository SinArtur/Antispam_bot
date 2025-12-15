"""Главный файл для запуска Telegram-бота модератора."""
import asyncio
import signal
import sys
from telegram import Update
from telegram.ext import Application, MessageHandler, filters

from config.settings import settings
from bot.utils.flood_controller import FloodController
from bot.utils.logger import setup_logger
from bot.handlers.message_handler import handle_message, handle_error

# Настраиваем логгер
logger = setup_logger(settings.LOG_LEVEL)


class TelegramModBot:
    """Основной класс бота-модератора."""
    
    def __init__(self):
        """Инициализирует бота."""
        # Валидируем настройки
        settings.validate()
        
        # Создаем контроллер флуда
        self.flood_controller = FloodController(
            max_consecutive_duplicates=settings.MAX_CONSECUTIVE_DUPLICATES,
            message_history_ttl=settings.MESSAGE_HISTORY_TTL,
            cleanup_interval=settings.HISTORY_CLEANUP_INTERVAL
        )
        
        # Создаем приложение бота
        self.application = Application.builder().token(settings.BOT_TOKEN).build()
        
        # Сохраняем контроллер в данных бота
        self.application.bot_data["flood_controller"] = self.flood_controller
        
        # Флаг для остановки (будет создан в start())
        self._stop_event = None
        
        # Регистрируем обработчики
        self._register_handlers()
    
    def _register_handlers(self):
        """Регистрирует обработчики сообщений."""
        # Обработчик текстовых сообщений (кроме команд), стикеров, анимированных эмодзи и медиа с подписями
        text_filter = filters.TEXT & ~filters.COMMAND
        caption_filter = filters.CAPTION & ~filters.COMMAND
        sticker_filter = filters.Sticker.ALL
        dice_filter = filters.Dice.ALL  # Анимированные эмодзи (🎲, 🎯, 🎰, 🏀, ⚽, 🎳)
        
        # Объединяем фильтры: текст (кроме команд), подписи, стикеры или анимированные эмодзи
        message_filter = text_filter | caption_filter | sticker_filter | dice_filter
        
        self.application.add_handler(
            MessageHandler(message_filter, handle_message)
        )
        
        # Обработчик ошибок
        self.application.add_error_handler(handle_error)
        
        logger.info("Обработчики зарегистрированы")
    
    def _setup_signal_handlers(self):
        """Настраивает обработчики сигналов для корректного завершения."""
        def signal_handler(signum, frame):
            logger.info(f"Получен сигнал {signum}, завершаем работу...")
            # Устанавливаем событие остановки
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.call_soon_threadsafe(self._stop_event.set)
                else:
                    self._stop_event.set()
            except RuntimeError:
                # Если event loop не запущен, просто устанавливаем флаг
                self._stop_event.set()
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
    
    async def start(self):
        """Запускает бота."""
        try:
            # Создаем событие остановки в async контексте
            self._stop_event = asyncio.Event()
            
            # Настраиваем обработку сигналов для корректного завершения
            self._setup_signal_handlers()
            
            # Запускаем задачу очистки истории
            self.flood_controller.start_cleanup_task()
            
            # Получаем информацию о боте
            bot_info = await self.application.bot.get_me()
            logger.info(f"Бот запущен: @{bot_info.username} ({bot_info.first_name})")
            
            # Запускаем бота
            await self.application.initialize()
            await self.application.start()
            await self.application.updater.start_polling(
                allowed_updates=[Update.MESSAGE],
                drop_pending_updates=True
            )
            
            logger.info("Бот готов к работе. Ожидание сообщений...")
            
            # Ожидаем сигнала остановки
            await self._stop_event.wait()
            
        except Exception as e:
            logger.error(f"Ошибка при запуске бота: {e}", exc_info=True)
            raise
        finally:
            await self.stop()
    
    async def stop(self):
        """Останавливает бота."""
        logger.info("Остановка бота...")
        
        # Останавливаем задачу очистки
        self.flood_controller.stop_cleanup_task()
        
        # Останавливаем приложение
        if self.application.updater and self.application.updater.running:
            await self.application.updater.stop()
        if self.application.running:
            await self.application.stop()
        await self.application.shutdown()
        
        logger.info("Бот остановлен")


async def main():
    """Главная функция для запуска бота."""
    bot = TelegramModBot()
    await bot.start()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("Получено прерывание от пользователя")
    except Exception as e:
        logger.error(f"Критическая ошибка: {e}", exc_info=True)
        sys.exit(1)

