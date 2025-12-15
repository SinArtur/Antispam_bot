# Решение проблем

## Ошибка "error getting credentials" при сборке

Эта ошибка возникает, когда Docker не может получить доступ к Docker Hub. Решения:

### Решение 1: Очистить кэш и перезагрузить

```bash
# В WSL
cd /mnt/c/Users/sinan/AntiSPAM

# Очистить кэш Docker
docker system prune -a

# Попробовать загрузить образ
docker pull python:3.11-slim

# Затем собрать
docker-compose build --no-cache
docker-compose up -d
```

### Решение 2: Проверить Docker Desktop

Если используете Docker Desktop в Windows:

1. Откройте Docker Desktop
2. Проверьте, что он запущен
3. В настройках проверьте "Use the WSL 2 based engine"
4. Перезапустите Docker Desktop

### Решение 3: Использовать локальный запуск (без Docker)

Если Docker не работает, можно запустить бота напрямую:

```bash
# В WSL
cd /mnt/c/Users/sinan/AntiSPAM

# Установить зависимости
pip install -r requirements.txt

# Запустить бота
python -m bot.main
```

### Решение 4: Проверить сеть

```bash
# Проверить доступность Docker Hub
ping registry-1.docker.io

# Проверить DNS
nslookup docker.io
```

## Другие проблемы

### Бот не запускается

1. Проверьте `.env` файл:
   ```bash
   cat .env
   ```

2. Проверьте токен бота

3. Проверьте логи:
   ```bash
   docker-compose logs telegram-bot
   ```

### Изменения не применяются

1. Убедитесь, что используете `--build`:
   ```bash
   docker-compose up -d --build
   ```

2. Проверьте, что файлы изменены:
   ```bash
   ls -la bot/handlers/message_handler.py
   ```

3. Полная пересборка:
   ```bash
   docker-compose down
   docker-compose build --no-cache
   docker-compose up -d
   ```

