"""Модуль для контроля флуда сообщений."""
import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple


@dataclass
class MessageRecord:
    """Запись о сообщении для отслеживания флуда."""
    message_id: int
    content_id: str  # text для текстовых сообщений, file_unique_id для стикеров
    content_type: str  # 'text' или 'sticker'
    user_id: int
    timestamp: datetime
    chat_id: int


@dataclass
class UserMessageHistory:
    """История сообщений пользователя в чате."""
    messages: List[MessageRecord] = field(default_factory=list)
    last_warning_time: Optional[datetime] = None
    violation_count: int = 0
    last_warning_message_id: Optional[int] = None  # ID последнего предупреждения для редактирования


class FloodController:
    """Контроллер для обнаружения и предотвращения флуда."""
    
    def __init__(
        self,
        max_consecutive_duplicates: int = 2,
        message_history_ttl: int = 600,
        cleanup_interval: int = 600
    ):
        """
        Инициализирует контроллер флуда.
        
        Args:
            max_consecutive_duplicates: Максимальное количество одинаковых сообщений подряд
            message_history_ttl: Время жизни истории сообщений в секундах
            cleanup_interval: Интервал очистки истории в секундах
        """
        self.max_consecutive_duplicates = max_consecutive_duplicates
        self.message_history_ttl = message_history_ttl
        self.cleanup_interval = cleanup_interval
        
        # Структура: {chat_id: {user_id: UserMessageHistory}}
        self.chat_histories: Dict[int, Dict[int, UserMessageHistory]] = defaultdict(
            lambda: defaultdict(UserMessageHistory)
        )
        
        # Отслеживание удаленных сообщений: {(chat_id, message_id)}
        self.deleted_messages: set = set()
        
        # Запускаем задачу очистки истории
        self._cleanup_task: Optional[asyncio.Task] = None
    
    def start_cleanup_task(self):
        """Запускает периодическую очистку истории."""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._periodic_cleanup())
    
    def stop_cleanup_task(self):
        """Останавливает задачу очистки."""
        if self._cleanup_task and not self._cleanup_task.done():
            self._cleanup_task.cancel()
    
    async def _periodic_cleanup(self):
        """Периодически очищает старую историю сообщений."""
        while True:
            try:
                await asyncio.sleep(self.cleanup_interval)
                self._cleanup_old_messages()
            except asyncio.CancelledError:
                break
            except Exception as e:
                # Логируем ошибку, но продолжаем работу
                print(f"Ошибка при очистке истории: {e}")
    
    def _cleanup_old_messages(self):
        """Удаляет старые записи из истории."""
        cutoff_time = datetime.now() - timedelta(seconds=self.message_history_ttl)
        
        for chat_id in list(self.chat_histories.keys()):
            for user_id in list(self.chat_histories[chat_id].keys()):
                history = self.chat_histories[chat_id][user_id]
                
                # Удаляем старые сообщения
                old_message_ids = {
                    msg.message_id 
                    for msg in history.messages 
                    if msg.timestamp <= cutoff_time
                }
                
                history.messages = [
                    msg for msg in history.messages
                    if msg.timestamp > cutoff_time
                ]
                
                # Удаляем старые записи из deleted_messages
                for msg_id in old_message_ids:
                    self.deleted_messages.discard((chat_id, msg_id))
                
                # Если история пуста, удаляем запись пользователя
                if not history.messages:
                    del self.chat_histories[chat_id][user_id]
            
            # Если в чате нет пользователей, удаляем чат
            if not self.chat_histories[chat_id]:
                del self.chat_histories[chat_id]
    
    def is_command(self, text: Optional[str]) -> bool:
        """
        Проверяет, является ли текст командой.
        
        Args:
            text: Текст сообщения (может быть None)
        
        Returns:
            True, если это команда
        """
        if not text:
            return False
        return text.strip().startswith("/")
    
    def check_flood(
        self,
        chat_id: int,
        user_id: int,
        message_id: int,
        content_id: str,
        content_type: str
    ) -> Tuple[bool, List[int]]:
        """
        Проверяет сообщение на флуд.
        
        Args:
            chat_id: ID чата
            user_id: ID пользователя
            message_id: ID сообщения
            content_id: ID контента (текст или file_unique_id стикера)
            content_type: Тип контента ('text' или 'sticker')
        
        Returns:
            Tuple[bool, List[int]]: (есть_флуд, список_id_сообщений_для_удаления)
        """
        # Игнорируем команды (только для текстовых сообщений)
        if content_type == 'text' and self.is_command(content_id):
            return False, []
        
        # Получаем историю пользователя в чате
        user_history = self.chat_histories[chat_id][user_id]
        
        # Создаем запись о текущем сообщении
        current_message = MessageRecord(
            message_id=message_id,
            content_id=content_id,
            content_type=content_type,
            user_id=user_id,
            timestamp=datetime.now(),
            chat_id=chat_id
        )
        
        # Добавляем сообщение в историю
        user_history.messages.append(current_message)
        
        # Логируем для отладки стикеров и анимированных эмодзи
        if content_type == 'sticker':
            print(f"[DEBUG] Стикер добавлен в историю: content_id={content_id}, "
                  f"всего сообщений в истории: {len(user_history.messages)}")
        elif content_type == 'dice':
            print(f"[DEBUG] Анимированный эмодзи добавлен в историю: content_id={content_id}, "
                  f"всего сообщений в истории: {len(user_history.messages)}")
        
        # Проверяем на флуд
        messages_to_delete = []
        
        # Ищем последовательность одинаковых сообщений
        consecutive_count = 1
        last_content_id = content_id
        last_content_type = content_type
        
        # Проходим по истории в обратном порядке
        for i in range(len(user_history.messages) - 2, -1, -1):
            msg = user_history.messages[i]
            
            # Если сообщение слишком старое, прекращаем проверку
            if (datetime.now() - msg.timestamp).total_seconds() > self.message_history_ttl:
                break
            
            # Если контент совпадает (и тип тоже), увеличиваем счетчик
            if msg.content_id == last_content_id and msg.content_type == last_content_type:
                consecutive_count += 1
                if content_type == 'sticker':
                    print(f"[DEBUG] Найдено совпадение стикера: consecutive_count={consecutive_count}")
                elif content_type == 'dice':
                    print(f"[DEBUG] Найдено совпадение анимированного эмодзи: consecutive_count={consecutive_count}")
            else:
                # Если контент отличается, прекращаем подсчет
                break
        
        # Если превышен лимит, помечаем сообщения для удаления
        if consecutive_count > self.max_consecutive_duplicates:
            # Получаем список сообщений для удаления
            candidate_messages = user_history.messages[-consecutive_count + self.max_consecutive_duplicates:]
            
            # Фильтруем: исключаем уже удаленные сообщения
            messages_to_delete = [
                msg.message_id
                for msg in candidate_messages
                if (chat_id, msg.message_id) not in self.deleted_messages
            ]
            
            # Также удаляем из истории уже удаленные сообщения для оптимизации
            user_history.messages = [
                msg for msg in user_history.messages
                if (chat_id, msg.message_id) not in self.deleted_messages
            ]
            
            # Увеличиваем счетчик нарушений только если есть сообщения для удаления
            if messages_to_delete:
                user_history.violation_count += 1
                return True, messages_to_delete
        
        return False, []
    
    def get_violation_count(self, chat_id: int, user_id: int) -> int:
        """Возвращает количество нарушений пользователя."""
        if chat_id in self.chat_histories and user_id in self.chat_histories[chat_id]:
            return self.chat_histories[chat_id][user_id].violation_count
        return 0
    
    def reset_violation_count(self, chat_id: int, user_id: int):
        """Сбрасывает счетчик нарушений пользователя."""
        if chat_id in self.chat_histories and user_id in self.chat_histories[chat_id]:
            self.chat_histories[chat_id][user_id].violation_count = 0
    
    def mark_as_deleted(self, chat_id: int, message_id: int):
        """Отмечает сообщение как удаленное и удаляет из истории."""
        self.deleted_messages.add((chat_id, message_id))
        
        # Сразу удаляем из истории для оптимизации
        if chat_id in self.chat_histories:
            for user_id in list(self.chat_histories[chat_id].keys()):
                user_history = self.chat_histories[chat_id][user_id]
                # Удаляем сообщение из истории
                user_history.messages = [
                    msg for msg in user_history.messages
                    if msg.message_id != message_id
                ]
                # Если история пуста, удаляем запись пользователя
                if not user_history.messages:
                    del self.chat_histories[chat_id][user_id]
        
        # Очищаем старые записи (старше TTL) из deleted_messages
        # Это делается периодически в _cleanup_old_messages

