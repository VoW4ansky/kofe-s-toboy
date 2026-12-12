# Кофе с тобой

Сайт меню кофейни на Django. В репозитории есть также статическая демо-версия для GitHub Pages: каталог, фильтры, корзина и настройка напитков работают в браузере. Оформление заказа, оплата, аккаунты и серверная часть на GitHub Pages не запускаются.

## Локальный запуск

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python manage.py migrate
python manage.py loaddata catalog
python manage.py runserver
```

Для локальной разработки используется временный ключ. Для размещения Django-приложения на сервере задайте `DJANGO_SECRET_KEY` через переменные окружения.

## Публикация демо на GitHub Pages

Загрузите проект в публичный GitHub-репозиторий с веткой `main`. Workflow в `.github/workflows/pages.yml` автоматически соберёт статическое меню и опубликует его на GitHub Pages при push. Страница доступна по адресу `https://<владелец>.github.io/<репозиторий>/`.
