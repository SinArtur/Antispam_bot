"""Обработчик сообщений для контроля флуда."""
import asyncio
from typing import Optional
from telegram import Update
from telegram.ext import ContextTypes
from telegram.error import TelegramError

from bot.utils.flood_controller import FloodController
from bot.utils.logger import setup_logger
from bot.utils.sheriff_messages import get_sheriff_message
from config.settings import settings

logger = setup_logger(settings.LOG_LEVEL)


async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обрабатывает входящие сообщения и проверяет на флуд.
    
    Args:
        update: Обновление от Telegram
        context: Контекст бота
    """
    if not update.message:
        return
    
    message = update.message
    # Используем правильный способ получения chat_id
    chat_id = message.chat.id
    user_id = message.from_user.id
    message_id = message.message_id
    
    # Получаем thread_id для форумов (топик, в котором находится сообщение)
    message_thread_id = getattr(message, 'message_thread_id', None)
    
    # Определяем тип контента и его ID
    content_id = None
    content_type = None
    
    # Проверяем анимированные эмодзи (dice, dart, slot machine и т.д.)
    if message.dice:
        content_id = message.dice.emoji  # Используем emoji как идентификатор (🎲, 🎯, 🎰, 🏀, ⚽, 🎳)
        content_type = 'dice'
        logger.info(
            f"Анимированный эмодзи обнаружен: emoji={content_id}, "
            f"value={message.dice.value}, "
            f"user_id={user_id}, chat_id={chat_id}, message_id={message_id}, thread_id={message_thread_id}"
        )
    # Проверяем стикер
    elif message.sticker:
        content_id = message.sticker.file_unique_id
        content_type = 'sticker'
        logger.info(
            f"Стикер обнаружен: file_unique_id={content_id}, "
            f"file_id={message.sticker.file_id}, "
            f"set_name={message.sticker.set_name}, "
            f"user_id={user_id}, chat_id={chat_id}, message_id={message_id}, thread_id={message_thread_id}"
        )
    # Проверяем текст (включая эмодзи, которые являются текстом)
    elif message.text:
        content_id = message.text
        content_type = 'text'
        # Логируем эмодзи для отладки
        if len(message.text.strip()) <= 5 and any(ord(c) > 127 for c in message.text):
            logger.info(
                f"Эмодзи/символ обнаружен: text='{message.text}', "
                f"user_id={user_id}, chat_id={chat_id}, message_id={message_id}, thread_id={message_thread_id}"
            )
    # Проверяем текст в caption (для медиа с подписью)
    elif message.caption:
        content_id = message.caption
        content_type = 'text'
    else:
        # Игнорируем другие типы сообщений
        return
    
    # Получаем контроллер флуда из контекста
    flood_controller: Optional[FloodController] = context.bot_data.get("flood_controller")
    
    if not flood_controller:
        logger.error("FloodController не инициализирован!")
        return
    
    try:
        # Логируем для отладки (только для стикеров)
        if content_type == 'sticker':
            logger.info(
                f"Обработка стикера file_unique_id={content_id} от пользователя {user_id} "
                f"в чате {chat_id}, message_id={message_id}"
            )
        
        # Проверяем на флуд
        is_flood, messages_to_delete = flood_controller.check_flood(
            chat_id=chat_id,
            user_id=user_id,
            message_id=message_id,
            content_id=content_id,
            content_type=content_type
        )
        
        # Логируем результат проверки для отладки
        if is_flood:
            logger.info(
                f"Обнаружен флуд: {len(messages_to_delete)} сообщений для удаления "
                f"(тип: {content_type}, пользователь: {user_id}, content_id={content_id[:50] if len(content_id) > 50 else content_id})"
            )
        elif content_type == 'text' and len(content_id.strip()) <= 5:
            # Логируем короткие текстовые сообщения (эмодзи) для отладки
            logger.debug(
                f"Проверка короткого сообщения: content_id='{content_id}', "
                f"is_flood={is_flood}, user_id={user_id}"
            )
        
        if is_flood and messages_to_delete:
            # Дополнительно фильтруем - исключаем уже удаленные сообщения
            messages_to_actually_delete = [
                msg_id for msg_id in messages_to_delete 
                if msg_id != message_id  # Не удаляем текущее сообщение сразу
                and (chat_id, msg_id) not in flood_controller.deleted_messages  # Исключаем уже удаленные
            ]
            
            # Удаляем лишние сообщения параллельно для ускорения
            deleted_count = 0
            last_deleted_id = None
            
            # Удаляем сообщения параллельно (без задержек для ускорения)
            async def delete_single_message(msg_id: int) -> Optional[int]:
                """Удаляет одно сообщение и возвращает его ID при успехе."""
                # Дополнительная проверка перед удалением
                if (chat_id, msg_id) in flood_controller.deleted_messages:
                    return None
                    
                try:
                    await context.bot.delete_message(
                        chat_id=chat_id,
                        message_id=msg_id
                    )
                    # Отмечаем сообщение как удаленное СРАЗУ после успешного удаления
                    flood_controller.mark_as_deleted(chat_id, msg_id)
                    logger.info(
                        f"Удалено сообщение {msg_id} от пользователя {user_id} "
                        f"в чате {chat_id}"
                    )
                    return msg_id
                except TelegramError as e:
                    # Игнорируем ошибки удаления (сообщение уже удалено, нет прав и т.д.)
                    error_msg = str(e) if hasattr(e, '__str__') else repr(e)
                    # Если сообщение не найдено, отмечаем его как удаленное
                    if "not found" in error_msg.lower():
                        flood_controller.mark_as_deleted(chat_id, msg_id)
                    # Не логируем "not found" как предупреждение - это нормально
                    elif "replied" not in error_msg.lower():
                        logger.debug(f"Не удалось удалить сообщение {msg_id}: {error_msg}")
                    return None
            
            # Удаляем все сообщения параллельно
            if messages_to_actually_delete:
                delete_tasks = [delete_single_message(msg_id) for msg_id in messages_to_actually_delete]
                results = await asyncio.gather(*delete_tasks, return_exceptions=True)
                deleted_count = sum(1 for r in results if r is not None and not isinstance(r, Exception))
                # Берем последний успешно удаленный ID (но не тот, который уже удален)
                valid_results = [r for r in results if r is not None and not isinstance(r, Exception)]
                last_deleted_id = valid_results[-1] if valid_results else None
            
            # Если текущее сообщение нужно удалить, удаляем его после остальных
            if message_id in messages_to_delete and (chat_id, message_id) not in flood_controller.deleted_messages:
                try:
                    await context.bot.delete_message(
                        chat_id=chat_id,
                        message_id=message_id
                    )
                    deleted_count += 1
                    # Отмечаем сообщение как удаленное
                    flood_controller.mark_as_deleted(chat_id, message_id)
                    last_deleted_id = message_id
                    logger.info(
                        f"Удалено текущее сообщение {message_id} от пользователя {user_id} "
                        f"в чате {chat_id}"
                    )
                except TelegramError as e:
                    error_msg = str(e) if hasattr(e, '__str__') else repr(e)
                    if "not found" in error_msg.lower():
                        flood_controller.mark_as_deleted(chat_id, message_id)
                    elif "replied" not in error_msg.lower():
                        logger.debug(
                            f"Не удалось удалить текущее сообщение {message_id}: {error_msg}"
                        )
            
            # Отправляем или редактируем предупреждение пользователю
            if deleted_count > 0:
                violation_count = flood_controller.get_violation_count(chat_id, user_id)
                warning_text = get_sheriff_message(deleted_count, violation_count)
                
                # Получаем историю пользователя для проверки последнего предупреждения
                user_history = flood_controller.chat_histories.get(chat_id, {}).get(user_id)
                last_warning_id = user_history.last_warning_message_id if user_history else None
                
                try:
                    # Параметры для отправки сообщения (включая thread_id для форумов)
                    send_params = {
                        "chat_id": chat_id,
                        "text": warning_text
                    }
                    if message_thread_id is not None:
                        send_params["message_thread_id"] = message_thread_id
                    
                    if last_warning_id:
                        # Пытаемся отредактировать существующее предупреждение
                        try:
                            await context.bot.edit_message_text(
                                chat_id=chat_id,
                                message_id=last_warning_id,
                                text=warning_text
                            )
                            logger.info(
                                f"Отредактировано предупреждение {last_warning_id} для пользователя {user_id} "
                                f"в чате {chat_id}, thread_id={message_thread_id}"
                            )
                        except TelegramError as edit_error:
                            # Если не удалось отредактировать (сообщение удалено и т.д.), создаем новое
                            error_msg = str(edit_error) if hasattr(edit_error, '__str__') else repr(edit_error)
                            if "not found" in error_msg.lower() or "message to edit not found" in error_msg.lower():
                                # Создаем новое предупреждение
                                warning_msg = await context.bot.send_message(**send_params)
                                if user_history:
                                    user_history.last_warning_message_id = warning_msg.message_id
                                logger.info(
                                    f"Создано новое предупреждение {warning_msg.message_id} для пользователя {user_id} "
                                    f"в чате {chat_id}, thread_id={message_thread_id} (старое не найдено)"
                                )
                            else:
                                logger.debug(f"Не удалось отредактировать предупреждение: {error_msg}")
                                # Создаем новое предупреждение
                                warning_msg = await context.bot.send_message(**send_params)
                                if user_history:
                                    user_history.last_warning_message_id = warning_msg.message_id
                    else:
                        # Создаем новое предупреждение
                        warning_msg = await context.bot.send_message(**send_params)
                        if user_history:
                            user_history.last_warning_message_id = warning_msg.message_id
                        logger.info(
                            f"Создано предупреждение {warning_msg.message_id} для пользователя {user_id} "
                            f"в чате {chat_id}, thread_id={message_thread_id}"
                        )
                except TelegramError as e:
                    error_msg = str(e) if hasattr(e, '__str__') else repr(e)
                    logger.error(
                        f"Не удалось отправить предупреждение пользователю {user_id} в чате {chat_id}: {error_msg}"
                    )
        
    except Exception as e:
        logger.error(
            f"Ошибка при обработке сообщения {message_id} от пользователя {user_id}: {e}",
            exc_info=True
        )


async def handle_error(update: Optional[Update], context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Обрабатывает ошибки бота.
    
    Args:
        update: Обновление от Telegram (может быть None)
        context: Контекст бота
    """
    error = context.error
    
    if isinstance(error, TelegramError):
        error_msg = str(error) if hasattr(error, '__str__') else repr(error)
        # Не логируем как ошибку, если сообщение уже удалено или не найдено - это нормально
        if "not found" in error_msg.lower() or "replied" in error_msg.lower():
            logger.debug(f"Telegram API: {error_msg}")
        else:
            logger.warning(f"Ошибка Telegram API: {error_msg}")
    else:
        logger.error(f"Необработанная ошибка: {error}", exc_info=True)

