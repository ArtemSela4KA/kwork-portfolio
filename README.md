# Kwork portfolio: рабочие демо

Два законченных проекта, которые показывают навык, а не описывают его.
Оба запускаются локально, без внешних сервисов; секреты в репозиторий не попадают.

| Проект | Что показывает | Тесты |
|---|---|---|
| [`parser-demo/`](parser-demo/) | сбор данных с пагинацией, дедупликация, CSV/JSON, повторы при сбоях | 9 |
| [`bot-demo/`](bot-demo/) | Telegram-бот: мониторинг RSS, состояние между запусками, команды в чате | 23 |
| [`server-demo/`](server-demo/) | генератор конфигов VLESS+Reality и WireGuard, X25519 по RFC 7748, `install.sh` | 19 |

## Быстрый старт

```bash
git clone https://github.com/ArtemSela4KA/kwork-portfolio.git
cd kwork-portfolio

# парсер
cd parser-demo && pip install -r requirements.txt
python parser.py --source books --pages 2 --out output/books.csv
python -m unittest discover -s tests -v

# бот
cd ../bot-demo
python bot.py --dry-run          # без токена и без отправки
python -m unittest discover -s tests -v

# сервер
cd ../server-demo
python server_setup.py --protocol vless --out out --with-install
python -m unittest discover -s tests -v
```

## Принципы

- **Никаких фальшивых скриншотов.** Всё в репозитории запускается и даёт тот
  результат, который описан в README.
- **Стандартная библиотека где возможно.** У бота зависимостей нет вовсе, у парсера
  только `lxml`.
- **Уважение к чужим данным.** Вежливые задержки между запросами, только источники,
  где сбор не запрещён, никакого обхода капч и авторизации.

## Структура

```
parser-demo/   # парсер каталогов: parser.py, тесты, примеры выгрузок
bot-demo/      # Telegram-бот мониторинга: bot.py, monitor.py, тесты
```
