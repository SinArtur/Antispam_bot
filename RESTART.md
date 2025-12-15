# Инструкция по перезапуску контейнера

## Решение проблем с Docker

### Ошибка "error getting credentials"

Если вы видите ошибку `error getting credentials`, попробуйте:

```bash
# 1. Очистить кэш Docker
docker system prune -a

# 2. Попробовать загрузить образ вручную
docker pull python:3.11-slim

# 3. Если проблема с credentials, попробуйте выйти и войти в Docker Hub
docker logout
docker login

# 4. Или попробуйте без аутентификации (для публичных образов)
docker pull python:3.11-slim --platform linux/amd64
```

### Если образ не загружается

```bash
# Попробуйте использовать другой базовый образ или зеркало
# Или проверьте интернет-соединение
ping docker.io
```

## Быстрый перезапуск (рекомендуется)

```bash
# Остановить контейнер
docker-compose down

# Запустить заново (с пересборкой, если были изменения в коде)
docker-compose up -d --build
```

## Перезапуск без пересборки (если код не менялся)

```bash
# Просто перезапустить контейнер
docker-compose restart
```

## Полный перезапуск (если есть проблемы)

```bash
# Остановить и удалить контейнер
docker-compose down

# Удалить старый образ (опционально)
docker rmi telegram-mod-bot_telegram-bot

# Пересобрать и запустить
docker-compose up -d --build
```

## Просмотр логов

```bash
# Просмотр логов в реальном времени
docker-compose logs -f telegram-bot

# Просмотр последних 100 строк
docker-compose logs --tail=100 telegram-bot
```

## Проверка статуса

```bash
# Проверить, запущен ли контейнер
docker-compose ps

# Проверить логи контейнера
docker logs telegram-mod-bot
```

## Если изменения не применяются

1. **Убедитесь, что файлы изменены:**
   ```bash
   # Проверьте дату изменения файлов
   ls -la bot/handlers/message_handler.py
   ```

2. **Пересоберите образ:**
   ```bash
   docker-compose build --no-cache
   docker-compose up -d
   ```

3. **Проверьте, что контейнер использует новые файлы:**
   ```bash
   # Войдите в контейнер
   docker exec -it telegram-mod-bot bash
   
   # Проверьте содержимое файла
   cat /app/bot/handlers/message_handler.py | head -20
   ```

## Важные замечания

- **Всегда используйте `--build`** при изменении кода Python
- **Проверяйте логи** после перезапуска: `docker-compose logs -f telegram-bot`
- **Если бот не запускается**, проверьте `.env` файл и токен бота

