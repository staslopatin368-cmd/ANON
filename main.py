import asyncio
import os

import hmac
import hashlib
import json
import time

from urllib.parse import parse_qsl

from pathlib import Path
from aiohttp import web

from aiogram import Bot, Dispatcher, F
from aiogram.filters import CommandStart, Command
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

from aiogram.types import (
    Message,
    InlineKeyboardMarkup,
    InlineKeyboardButton,
    CallbackQuery,
    FSInputFile,
    WebAppInfo
)

from dotenv import load_dotenv

from database import (
    init_db,
    get_profile,
    save_profile,
    update_profile,
    delete_profile,
    get_matching_profiles,
    add_like,
    add_skip,
    is_mutual_like,
    get_incoming_likes,
    create_chat_request,
    get_incoming_chat_requests,
    respond_chat_request,
    get_user_chats,
    send_message,
    get_chat_messages
)


load_dotenv()

TOKEN = os.getenv("BOT_TOKEN")

MINI_APP_URL = os.getenv("WEBAPP_URL")

if not MINI_APP_URL:
    raise ValueError("Не найден WEBAPP_URL")

if not TOKEN:
    raise ValueError("Не найден BOT_TOKEN в файле .env")


bot = Bot(token=TOKEN)
dp = Dispatcher(storage=MemoryStorage())

# WEB SERVER ДЛЯ MINI APP

BASE_DIR = Path(__file__).resolve().parent
WEBAPP_DIR = BASE_DIR / "webapp"

async def index_handler(request):
    return web.FileResponse(WEBAPP_DIR / "index.html")

async def static_handler(request):
    filename = request.match_info["filename"]
    file_path = (WEBAPP_DIR / filename).resolve()

    if WEBAPP_DIR.resolve() not in file_path.parents:
        raise web.HTTPForbidden()

    if not file_path.is_file():
        raise web.HTTPNotFound()

    return web.FileResponse(file_path)

def validate_telegram_data(init_data: str):
    try:
        data = dict(parse_qsl(init_data, keep_blank_values=True))

        received_hash = data.pop("hash", None)

        if not received_hash:
            return None

        data_check_string = "\n".join(
            f"{key}={value}"
            for key, value in sorted(data.items())
        )

        secret_key = hmac.new(
            b"WebAppData",
            TOKEN.encode(),
            hashlib.sha256
        ).digest()

        calculated_hash = hmac.new(
            secret_key,
            data_check_string.encode(),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(calculated_hash, received_hash):
            return None

        auth_date = int(data.get("auth_date", 0))

        if time.time() - auth_date > 86400 or auth_date > time.time() + 60:
            return None

        user = json.loads(data.get("user", "{}"))

        if not user.get("id"):
            return None

        return user

    except (ValueError, TypeError, json.JSONDecodeError):
        return None

async def auth_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    if not isinstance(init_data, str) or not init_data:
        return web.json_response(
            {"ok": False, "error": "Missing initData"},
            status=400
        )

    user = validate_telegram_data(init_data)

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid Telegram authorization"},
            status=401
        )

    profile = await asyncio.to_thread(get_profile, user["id"])
    return web.json_response({
        "ok": True,
        "user": {
            "id": user["id"],
            "first_name": user.get("first_name"),
            "username": user.get("username")
        },
        "has_profile": profile is not None
    })


async def my_profile_api(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    if not isinstance(init_data, str) or not init_data:
        return web.json_response(
            {"ok": False, "error": "Missing initData"},
            status=400
        )

    user = validate_telegram_data(init_data)

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    try:
        profile = await asyncio.to_thread(
            get_profile,
            user["id"]
        )

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        return web.json_response({
            "ok": True,
            "profile": {
                "nickname": profile["nickname"],
                "avatar": profile["avatar"],
                "age": profile["age"],
                "gender": profile["gender"],
                "city": profile["city"],
                "interests": profile["interests"],
                "bio": profile["bio"]
            }
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки своей анкеты")

        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить анкету"},
            status=500
        )


async def update_my_profile_api(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    if not isinstance(init_data, str) or not init_data:
        return web.json_response(
            {"ok": False, "error": "Missing initData"},
            status=400
        )

    user = validate_telegram_data(init_data)

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    nickname = body.get("nickname")
    age = body.get("age")
    gender = body.get("gender")
    city = body.get("city", "")
    interests = body.get("interests", "")
    bio = body.get("bio", "")

    if not isinstance(nickname, str) or not 2 <= len(nickname.strip()) <= 20:
        return web.json_response(
            {"ok": False, "error": "Никнейм должен содержать 2–20 символов"},
            status=400
        )

    if isinstance(age, bool) or not isinstance(age, int) or not 13 <= age <= 99:
        return web.json_response(
            {"ok": False, "error": "Возраст должен быть от 13 до 99 лет"},
            status=400
        )

    if gender not in ("male", "female"):
        return web.json_response(
            {"ok": False, "error": "Некорректный пол"},
            status=400
        )

    if not isinstance(city, str) or len(city.strip()) > 50:
        return web.json_response(
            {"ok": False, "error": "Некорректный город"},
            status=400
        )

    if not isinstance(interests, str) or len(interests.strip()) > 200:
        return web.json_response(
            {"ok": False, "error": "Некорректные интересы"},
            status=400
        )

    if not isinstance(bio, str) or len(bio.strip()) > 300:
        return web.json_response(
            {"ok": False, "error": "Некорректное описание"},
            status=400
        )

    try:
        profile = await asyncio.to_thread(get_profile, user["id"])

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        await asyncio.to_thread(
            update_profile,
            user["id"],
            nickname=nickname.strip(),
            age=age,
            gender=gender,
            city=city.strip() or None,
            interests=interests.strip() or None,
            bio=bio.strip() or None
        )

        return web.json_response({"ok": True})

    except Exception:
        import logging
        logging.exception("Ошибка обновления анкеты")

        return web.json_response(
            {"ok": False, "error": "Не удалось сохранить изменения"},
            status=500
        )


async def get_settings_api(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    try:
        profile = await asyncio.to_thread(get_profile, user["id"])

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        return web.json_response({
            "ok": True,
            "notifications": bool(profile["notifications"])
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки настроек")
        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить настройки"},
            status=500
        )


async def toggle_notifications_api(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    enabled = body.get("enabled")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if not isinstance(enabled, bool):
        return web.json_response(
            {"ok": False, "error": "Некорректное значение"},
            status=400
        )

    try:
        profile = await asyncio.to_thread(get_profile, user["id"])

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        await asyncio.to_thread(
            update_profile,
            user["id"],
            notifications=int(enabled)
        )

        return web.json_response({
            "ok": True,
            "notifications": enabled
        })

    except Exception:
        import logging
        logging.exception("Ошибка изменения уведомлений")
        return web.json_response(
            {"ok": False, "error": "Не удалось изменить настройки"},
            status=500
        )


async def delete_my_profile_api(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    try:
        profile = await asyncio.to_thread(get_profile, user["id"])

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        await asyncio.to_thread(delete_profile, user["id"])

        return web.json_response({"ok": True})

    except Exception:
        import logging
        logging.exception("Ошибка удаления анкеты")

        return web.json_response(
            {"ok": False, "error": "Не удалось удалить анкету"},
            status=500
        )


async def register_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    if not isinstance(init_data, str) or not init_data:
        return web.json_response(
            {"ok": False, "error": "Missing initData"},
            status=400
        )

    user = validate_telegram_data(init_data)

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid Telegram authorization"},
            status=401
        )

    nickname = body.get("nickname")
    age = body.get("age")
    gender = body.get("gender")
    city = body.get("city")
    interests = body.get("interests", "")
    bio = body.get("bio", "")

    if not isinstance(nickname, str) or not nickname.strip() or len(nickname.strip()) > 20:
        return web.json_response(
            {"ok": False, "error": "Некорректный никнейм"},
            status=400
        )

    if isinstance(age, bool) or not isinstance(age, int) or not 12 <= age <= 99:
        return web.json_response(
            {"ok": False, "error": "Некорректный возраст"},
            status=400
        )

    if gender not in ("male", "female"):
        return web.json_response(
            {"ok": False, "error": "Некорректный пол"},
            status=400
        )

    if not isinstance(city, str) or not city.strip() or len(city.strip()) > 50:
        return web.json_response(
            {"ok": False, "error": "Некорректный город"},
            status=400
        )

    if not isinstance(interests, str) or len(interests) > 200:
        return web.json_response(
            {"ok": False, "error": "Некорректные интересы"},
            status=400
        )

    if not isinstance(bio, str) or len(bio) > 300:
        return web.json_response(
            {"ok": False, "error": "Некорректное описание"},
            status=400
        )

    user_id = user["id"]

    profile = await asyncio.to_thread(get_profile, user_id)

    if profile:
        return web.json_response(
            {"ok": False, "error": "Анкета уже существует"},
            status=409
        )

    try:
        await asyncio.to_thread(
            save_profile,
            user_id,
            nickname.strip(),
            None,
            age,
            gender,
            city.strip(),
            interests.strip(),
            bio.strip()
        )
    except Exception:
        import logging
        logging.exception("Ошибка сохранения анкеты")
        return web.json_response(
            {"ok": False, "error": "Не удалось сохранить анкету"},
            status=500
        )

    return web.json_response({"ok": True})


async def browse_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    if not isinstance(init_data, str) or not init_data:
        return web.json_response(
            {"ok": False, "error": "Missing initData"},
            status=400
        )

    user = validate_telegram_data(init_data)

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid Telegram authorization"},
            status=401
        )

    user_id = user["id"]

    profile = await asyncio.to_thread(get_profile, user_id)

    if not profile:
        return web.json_response(
            {"ok": False, "error": "Сначала создай анкету"},
            status=403
        )

    try:
        profiles = await asyncio.to_thread(
            get_matching_profiles,
            user_id
        )

        result = []

        for item in profiles:
            result.append({
                "id": item["user_id"],
                "nickname": item["nickname"],
                "age": item["age"],
                "city": item["city"],
                "interests": item["interests"],
                "bio": item["bio"],
                "avatar": item["avatar"]
            })

        return web.json_response({
            "ok": True,
            "profiles": result
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки анкет")

        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить анкеты"},
            status=500
        )


async def like_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    target_id = body.get("profile_id")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(target_id, bool) or not isinstance(target_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID анкеты"},
            status=400
        )

    user_id = user["id"]

    try:
        current_profile = await asyncio.to_thread(get_profile, user_id)
        target_profile = await asyncio.to_thread(get_profile, target_id)

        if not current_profile or not target_profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        incoming_likes = await asyncio.to_thread(
            get_incoming_likes, user_id
        )

        is_incoming_like = target_id in [
            profile["user_id"] for profile in incoming_likes
        ]

        matching_profiles = await asyncio.to_thread(
            get_matching_profiles, user_id
        )

        is_available_in_feed = target_id in [
            profile["user_id"] for profile in matching_profiles
        ]

        if not is_incoming_like and not is_available_in_feed:
            return web.json_response(
                {"ok": False, "error": "Эта анкета сейчас недоступна"},
                status=403
            )

        await asyncio.to_thread(add_like, user_id, target_id)

        mutual = await asyncio.to_thread(
            is_mutual_like, user_id, target_id
        )

        return web.json_response({
            "ok": True,
            "mutual": mutual
        })

    except Exception:
        import logging
        logging.exception("Ошибка отправки лайка")
        return web.json_response(
            {"ok": False, "error": "Не удалось поставить лайк"},
            status=500
        )


async def skip_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    target_id = body.get("profile_id")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(target_id, bool) or not isinstance(target_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID анкеты"},
            status=400
        )

    user_id = user["id"]

    try:
        current_profile = await asyncio.to_thread(get_profile, user_id)
        target_profile = await asyncio.to_thread(get_profile, target_id)

        if not current_profile or not target_profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        incoming_likes = await asyncio.to_thread(
            get_incoming_likes, user_id
        )

        is_incoming_like = target_id in [
            profile["user_id"] for profile in incoming_likes
        ]

        matching_profiles = await asyncio.to_thread(
            get_matching_profiles, user_id
        )

        is_available_in_feed = target_id in [
            profile["user_id"] for profile in matching_profiles
        ]

        if not is_incoming_like and not is_available_in_feed:
            return web.json_response(
                {"ok": False, "error": "Эта анкета сейчас недоступна"},
                status=403
            )
            

        await asyncio.to_thread(add_skip, user_id, target_id)

        return web.json_response({"ok": True})

    except Exception:
        import logging
        logging.exception("Ошибка пропуска анкеты")
        return web.json_response(
            {"ok": False, "error": "Не удалось пропустить анкету"},
            status=500
        )

async def incoming_likes_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")

    user = (
        validate_telegram_data(init_data)
        if isinstance(init_data, str)
        else None
    )

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    user_id = user["id"]

    try:
        profile = await asyncio.to_thread(get_profile, user_id)

        if not profile:
            return web.json_response(
                {"ok": False, "error": "Анкета не найдена"},
                status=404
            )

        likes = await asyncio.to_thread(
            get_incoming_likes,
            user_id
        )

        result = [
            {
                "id": item["user_id"],
                "nickname": item["nickname"],
                "avatar": item["avatar"],
                "age": item["age"],
                "city": item["city"],
                "interests": item["interests"],
                "bio": item["bio"],
                "mutual": item["mutual"]
            }
            for item in likes
        ]

        return web.json_response({
            "ok": True,
            "likes": result
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки входящих лайков")

        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить лайки"},
            status=500
        )


async def create_chat_request_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    recipient_id = body.get("recipient_id")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(recipient_id, bool) or not isinstance(recipient_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID пользователя"},
            status=400
        )

    try:
        request_id = await asyncio.to_thread(
            create_chat_request,
            user["id"],
            recipient_id
        )

        if not request_id:
            return web.json_response({
                "ok": False,
                "error": "Нельзя отправить приглашение. Проверьте взаимную симпатию или наличие чата."
            }, status=400)

        return web.json_response({
            "ok": True,
            "request_id": request_id
        })

    except Exception:
        import logging
        logging.exception("Ошибка создания приглашения")
        return web.json_response(
            {"ok": False, "error": "Не удалось отправить приглашение"},
            status=500
        )


async def incoming_chat_requests_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    try:
        requests = await asyncio.to_thread(
            get_incoming_chat_requests,
            user["id"]
        )

        return web.json_response({
            "ok": True,
            "requests": requests
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки приглашений")
        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить приглашения"},
            status=500
        )


async def respond_chat_request_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    request_id = body.get("request_id")
    accept = body.get("accept")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(request_id, bool) or not isinstance(request_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID приглашения"},
            status=400
        )

    if not isinstance(accept, bool):
        return web.json_response(
            {"ok": False, "error": "Некорректный ответ"},
            status=400
        )

    try:
        result = await asyncio.to_thread(
            respond_chat_request,
            request_id,
            user["id"],
            accept
        )

        if result is None:
            return web.json_response(
                {"ok": False, "error": "Приглашение недоступно или симпатия больше не взаимна"},
                status=400
            )

        return web.json_response({
            "ok": True,
            "result": result,
            "chat_id": result if accept else None
        })

    except Exception:
        import logging
        logging.exception("Ошибка ответа на приглашение")
        return web.json_response(
            {"ok": False, "error": "Не удалось обработать приглашение"},
            status=500
        )


async def chats_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    try:
        chats = await asyncio.to_thread(
            get_user_chats,
            user["id"]
        )

        return web.json_response({
            "ok": True,
            "chats": chats
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки чатов")
        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить чаты"},
            status=500
        )


async def chat_messages_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    chat_id = body.get("chat_id")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(chat_id, bool) or not isinstance(chat_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID чата"},
            status=400
        )

    try:
        messages = await asyncio.to_thread(
            get_chat_messages,
            chat_id,
            user["id"]
        )

        return web.json_response({
            "ok": True,
            "messages": messages
        })

    except Exception:
        import logging
        logging.exception("Ошибка загрузки сообщений")
        return web.json_response(
            {"ok": False, "error": "Не удалось загрузить сообщения"},
            status=500
        )


async def send_message_handler(request):
    try:
        body = await request.json()
    except (ValueError, TypeError):
        return web.json_response(
            {"ok": False, "error": "Invalid JSON"},
            status=400
        )

    init_data = body.get("initData")
    chat_id = body.get("chat_id")
    content = body.get("content")

    user = validate_telegram_data(init_data) if isinstance(init_data, str) else None

    if not user:
        return web.json_response(
            {"ok": False, "error": "Invalid authorization"},
            status=401
        )

    if isinstance(chat_id, bool) or not isinstance(chat_id, int):
        return web.json_response(
            {"ok": False, "error": "Некорректный ID чата"},
            status=400
        )

    if not isinstance(content, str) or not content.strip() or len(content) > 2000:
        return web.json_response(
            {"ok": False, "error": "Сообщение должно содержать от 1 до 2000 символов"},
            status=400
        )

    try:
        message = await asyncio.to_thread(
            send_message,
            chat_id,
            user["id"],
            content
        )

        if not message:
            return web.json_response(
                {"ok": False, "error": "Не удалось отправить сообщение"},
                status=403
            )

        return web.json_response({
            "ok": True,
            "message": message
        })

    except Exception:
        import logging
        logging.exception("Ошибка отправки сообщения")
        return web.json_response(
            {"ok": False, "error": "Не удалось отправить сообщение"},
            status=500
        )


async def start_web_server():
    app = web.Application()
    app.router.add_get("/", index_handler)
    app.router.add_post("/api/auth", auth_handler)
    app.router.add_post("/api/incoming-likes", incoming_likes_handler)
    app.router.add_post("/api/my-profile", my_profile_api)
    app.router.add_post("/api/update-profile", update_my_profile_api)
    app.router.add_post("/api/settings", get_settings_api)
    app.router.add_post("/api/toggle-notifications", toggle_notifications_api)
    app.router.add_post("/api/delete-profile", delete_my_profile_api)
    app.router.add_post("/api/register", register_handler)
    app.router.add_post("/api/browse", browse_handler)
    app.router.add_post("/api/like", like_handler)
    app.router.add_post("/api/skip", skip_handler)
    app.router.add_post(
        "/api/chat-request",
        create_chat_request_handler
    )

    app.router.add_post(
        "/api/incoming-chat-requests",
        incoming_chat_requests_handler
    )

    app.router.add_post(
        "/api/respond-chat-request",
        respond_chat_request_handler
    )

    app.router.add_post(
        "/api/chats",
        chats_handler
    )

    app.router.add_post(
        "/api/chat-messages",
        chat_messages_handler
    )

    app.router.add_post(
        "/api/send-message",
        send_message_handler
    )
    app.router.add_get("/{filename}", static_handler)
    runner = web.AppRunner(app)
    await runner.setup()

    port = int(os.getenv("PORT", 8080))
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()

    print(f"Web server started on port {port}", flush=True)

    return runner

# ЭТАПЫ РЕГИСТРАЦИИ

class Registration(StatesGroup):
    nickname = State()
    avatar = State()
    age = State()
    gender = State()
    city = State()
    interests = State()
    bio = State()

class EditProfile(StatesGroup):
    waiting_value = State()

# ГЛАВНОЕ МЕНЮ

def get_main_menu(has_profile=False):

    if not has_profile:
        buttons = [
            [
                InlineKeyboardButton(
                    text="📝 Заполнить анкету",
                    callback_data="profile_create"
                )
            ]
        ]

    else:
        buttons = [
            [
                InlineKeyboardButton(
                    text="🔎 Найти собеседника",
                    callback_data="find_people"
                )
            ],
            [
                InlineKeyboardButton(
                    text="👤 Моя анкета",
                    callback_data="my_profile"
                ),
                InlineKeyboardButton(
                    text="⚙️ Настройки",
                    callback_data="settings"
                )
            ]
        ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_settings_menu(profile):

    notifications = profile["notifications"]

    notification_text = (
        "🔔 Уведомления: включены"
        if notifications
        else "🔕 Уведомления: выключены"
    )

    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="✏️ Изменить анкету",
                    callback_data="edit_profile"
                )
            ],
            [
                InlineKeyboardButton(
                    text=notification_text,
                    callback_data="toggle_notifications"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🗑 Удалить анкету",
                    callback_data="delete_profile"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Назад",
                    callback_data="back_menu"
                )
            ]
        ]
    )


def get_edit_profile_menu():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="👤 Никнейм",
                    callback_data="edit:nickname"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎭 Аватар",
                    callback_data="edit:avatar"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🎂 Возраст",
                    callback_data="edit:age"
                )
            ],
            [
                InlineKeyboardButton(
                    text="Пол",
                    callback_data="edit:gender"
                )
            ],
            [
                InlineKeyboardButton(
                    text="🏙 Город",
                    callback_data="edit:city"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⭐ Интересы",
                    callback_data="edit:interests"
                )
            ],
            [
                InlineKeyboardButton(
                    text="📝 О себе",
                    callback_data="edit:bio"
                )
            ],
            [
                InlineKeyboardButton(
                    text="⬅️ Назад",
                    callback_data="settings"
                )
            ]
        ]
    )

def get_delete_confirmation_menu():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="🗑 Да, удалить",
                    callback_data="confirm_delete"
                ),
                InlineKeyboardButton(
                    text="❌ Отмена",
                    callback_data="cancel_delete"
                )
            ]
        ]
    )

# КЛАВИАТУРА АВАТАРОВ


def get_avatar_keyboard():
    buttons = []

    for i in range(1, 25):
        avatar_key = f"avatar_{i:02d}"
        buttons.append(
            InlineKeyboardButton(
                text=f"Аватар {i}",
                callback_data=f"avatar:{avatar_key}"
            )
        )

    rows = [
        buttons[i:i + 3]
        for i in range(0, len(buttons), 3)
    ]

    return InlineKeyboardMarkup(inline_keyboard=rows)


AVATARS = {
    f"avatar_{i:02d}": f"avatar_{i:02d}.jpg"
    for i in range(1, 25)
}



def get_gender_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Мужской",
                    callback_data="gender:male"
                ),
                InlineKeyboardButton(
                    text="Женский",
                    callback_data="gender:female"
                )
            ]
        ]
    )




def get_skip_keyboard():
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text="Пропустить",
                    callback_data="skip"
                )
            ]
        ]
    )


# /START


@dp.message(CommandStart())
async def start_handler(message: Message):

    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                text="🚀 Запустить Mini App",
                web_app=WebAppInfo(url=MINI_APP_URL)
                )   
            ],
            [
                InlineKeyboardButton(
                    text="🆘 Поддержка",
                    url="https://t.me/ANON_supp"
                )
            ]
        ]
    )

    await message.answer(
        "Привет! 👋\n\n"
        "Добро пожаловать в ANON.\n"
        "Знакомство начинается с личности.\n\n"
        "Нажми кнопку ниже, чтобы начать.",
        reply_markup=keyboard
    )

# НАЧАЛО РЕГИСТРАЦИИ

@dp.callback_query(F.data == "profile_create")
async def profile_create(callback: CallbackQuery, state: FSMContext):

    await callback.answer()

    await state.clear()
    await state.set_state(Registration.nickname)

    await callback.message.answer(
        "Давай создадим твою анкету! ✨\n\n"
        "Для начала придумай себе никнейм."
    )


# НИКНЕЙМ


@dp.message(Registration.nickname)
async def nickname_handler(message: Message, state: FSMContext):

    nickname = message.text.strip() if message.text else ""

    if len(nickname) < 2 or len(nickname) > 20:
        await message.answer(
            "Ник должен содержать от 2 до 20 символов. Попробуй ещё раз."
        )
        return

    await state.update_data(nickname=nickname)
    await state.set_state(Registration.avatar)

    await message.answer(
        "Выбери свой аватар из 24 вариантов:"
    )

    for avatar_key, filename in AVATARS.items():
        avatar_path = os.path.join("avatars", filename)

        keyboard = InlineKeyboardMarkup(
            inline_keyboard=[
                [
                    InlineKeyboardButton(
                        text="Выбрать",
                        callback_data=f"avatar:{avatar_key}"
                    )
                ]
            ]
        )

        await message.answer_photo(
            photo=FSInputFile(avatar_path),
            caption=f"Аватар {avatar_key.split('_')[1]}",
            reply_markup=keyboard
        )



# АВАТАР

@dp.callback_query(
    Registration.avatar,
    F.data.startswith("avatar:")
)
async def avatar_handler(callback: CallbackQuery, state: FSMContext):

    avatar_key = callback.data.split(":")[1]
    avatar = AVATARS.get(avatar_key)

    if not avatar:
        await callback.answer("Неизвестный аватар", show_alert=True)
        return

    await state.update_data(avatar=avatar)
    await state.set_state(Registration.age)

    await callback.answer("Аватар выбран!")

    avatar_path = os.path.join("avatars", avatar)

    await callback.message.answer_photo(
        photo=FSInputFile(avatar_path),
        caption="Твой аватар выбран! ✅"
    )

    await callback.message.answer(
        "Сколько тебе лет? Введи число."
    )

# ВОЗРАСТ

@dp.message(Registration.age)
async def age_handler(message: Message, state: FSMContext):

    try:
        age = int(message.text)
    except (ValueError, TypeError):
        await message.answer("Введи возраст числом.")
        return

    if age < 13 or age > 99:
        await message.answer("Укажи возраст от 13 до 99 лет.")
        return

    await state.update_data(age=age)
    await state.set_state(Registration.gender)

    await message.answer(
        "Укажи свой пол:",
        reply_markup=get_gender_keyboard()
    )


# ПОЛ

@dp.callback_query(
    Registration.gender,
    F.data.startswith("gender:")
)
async def gender_handler(callback: CallbackQuery, state: FSMContext):

    gender = callback.data.split(":")[1]

    if gender not in ["male", "female"]:
        await callback.answer(
            "Выбери один из доступных вариантов.",
            show_alert=True
        )
        return

    await state.update_data(gender=gender)
    await state.set_state(Registration.city)

    await callback.answer()

    await callback.message.answer(
        "Из какого ты города?\n\n"
        "Это необязательно.",
        reply_markup=get_skip_keyboard()
    )

# ГОРОД

@dp.message(Registration.city)
async def city_handler(message: Message, state: FSMContext):

    city = message.text.strip() if message.text else ""

    if len(city) > 50:
        await message.answer("Слишком длинное название. Попробуй ещё раз.")
        return

    await state.update_data(city=city or None)
    await state.set_state(Registration.interests)

    await message.answer(
        "Расскажи о своих интересах.\n\n"
        "Например: музыка, игры, спорт, кино.",
        reply_markup=get_skip_keyboard()
    )


# ИНТЕРЕСЫ

@dp.message(Registration.interests)
async def interests_handler(message: Message, state: FSMContext):

    interests = message.text.strip() if message.text else ""

    if len(interests) > 200:
        await message.answer("Сократи интересы до 200 символов.")
        return

    await state.update_data(interests=interests or None)
    await state.set_state(Registration.bio)

    await message.answer(
        "Теперь напиши немного о себе.\n\n"
        "Это описание увидят другие пользователи.",
        reply_markup=get_skip_keyboard()
    )


# ОПИСАНИЕ

@dp.message(Registration.bio)
async def bio_handler(message: Message, state: FSMContext):

    bio = message.text.strip() if message.text else ""

    if len(bio) > 500:
        await message.answer("Описание должно быть не длиннее 500 символов.")
        return

    await state.update_data(bio=bio or None)

    await finish_registration(
        message,
        state,
        message.from_user.id
    )


# ПРОПУСК НЕОБЯЗАТЕЛЬНЫХ ШАГОВ

@dp.callback_query(
    F.data == "skip",
    Registration.city
)
async def skip_city(callback: CallbackQuery, state: FSMContext):

    await state.update_data(city=None)
    await state.set_state(Registration.interests)

    await callback.answer()

    await callback.message.answer(
        "Расскажи о своих интересах.\n\n"
        "Например: музыка, игры, спорт, кино.",
        reply_markup=get_skip_keyboard()
    )


@dp.callback_query(
    F.data == "skip",
    Registration.interests
)
async def skip_interests(callback: CallbackQuery, state: FSMContext):

    await state.update_data(interests=None)
    await state.set_state(Registration.bio)

    await callback.answer()

    await callback.message.answer(
        "Теперь напиши немного о себе.\n\n"
        "Это описание увидят другие пользователи.",
        reply_markup=get_skip_keyboard()
    )


@dp.callback_query(
    F.data == "skip",
    Registration.bio
)
async def skip_bio(callback: CallbackQuery, state: FSMContext):

    await state.update_data(bio=None)

    await callback.answer()

    await finish_registration(
        callback.message,
        state,
        callback.from_user.id
    )


# СОХРАНЕНИЕ АНКЕТЫ

async def finish_registration(
    message: Message,
    state: FSMContext,
    user_id: int
):

    data = await state.get_data()

    save_profile(
        user_id=user_id,
        nickname=data["nickname"],
        avatar=data["avatar"],
        age=data["age"],
        gender=data["gender"],
        city=data.get("city"),
        interests=data.get("interests"),
        bio=data.get("bio")
    )

    await state.clear()

    avatar_path = os.path.join("avatars", data["avatar"])

    caption = (
        "🎉 Твоя анкета создана!\n\n"
        f"👤 Ник: {data['nickname']}\n"
        f"🎂 Возраст: {data['age']}\n"
        f"Пол: {data['gender']}\n"
        f"Город: {data.get('city') or 'Не указан'}\n"
        f"Интересы: {data.get('interests') or 'Не указаны'}\n"
        f"О себе: {data.get('bio') or 'Не указано'}\n\n"
        "Теперь ты можешь пользоваться ANON!"
    )

    if os.path.isfile(avatar_path):
        await message.answer_photo(
            photo=FSInputFile(avatar_path),
            caption=caption
        )
    else:
        await message.answer(
            "Аватар не найден.\n\n" + caption
        )

    await message.answer(
        "Главное меню:",
        reply_markup=get_main_menu(True)
    )

# МОЯ АНКЕТА


@dp.callback_query(F.data == "my_profile")
async def my_profile_handler(callback: CallbackQuery):

    await callback.answer()

    profile = get_profile(callback.from_user.id)

    if not profile:
        await callback.message.answer(
            "Сначала необходимо заполнить анкету."
        )
        return

    caption = (
        f"👤 {profile['nickname']}\n"
        f"🎂 {profile['age']}\n"
        f"Пол: {profile['gender']}\n"
        f"Город: {profile['city'] or 'Не указан'}\n"
        f"Интересы: {profile['interests'] or 'Не указаны'}\n"
        f"О себе: {profile['bio'] or 'Не указано'}"
    )

    avatar_path = os.path.join(
        "avatars",
        profile["avatar"]
    )

    if os.path.isfile(avatar_path):
        await callback.message.answer_photo(
            photo=FSInputFile(avatar_path),
            caption=caption
        )
    else:
        await callback.message.answer(
            "Аватар не найден. Выбери новый в настройках.\n\n"
            + caption
        )



# ПОИСК И НАСТРОЙКИ — ПОКА ЗАГЛУШКИ


@dp.callback_query(F.data == "find_people")
async def find_people_handler(callback: CallbackQuery):

    await callback.answer()

    profiles = get_matching_profiles(callback.from_user.id)

    if not profiles:
        await callback.message.answer(
            "😔 Пока не удалось найти подходящих собеседников.\n\n"
            "Попробуй заглянуть позже!"
        )
        return

    profile = profiles[0]

    text = (
        f"👤 {profile['nickname']}\n"
        f"Возраст: {profile['age']}\n"
    )

    if profile["city"]:
        text += f"Город: {profile['city']}\n"

    if profile["interests"]:
        text += f"Интересы: {profile['interests']}\n"

    if profile["bio"]:
        text += f"\n{profile['bio']}"

    avatar_path = os.path.join(
        "avatars",
        profile["avatar"]
    )

    if os.path.isfile(avatar_path):
        await callback.message.answer_photo(
            photo=FSInputFile(avatar_path),
            caption=text
        )
    else:
        await callback.message.answer(
            "Аватар не найден.\n\n" + text
        )



@dp.callback_query(F.data == "settings")
async def settings_handler(callback: CallbackQuery):

    await callback.answer()

    profile = get_profile(callback.from_user.id)

    if not profile:
        await callback.message.answer(
            "Сначала необходимо заполнить анкету."
        )
        return

    await callback.message.answer(
        "⚙️ Настройки ANON:",
        reply_markup=get_settings_menu(profile)
    )

@dp.callback_query(F.data == "back_menu")
async def back_menu_handler(callback: CallbackQuery):
    await callback.answer()

    profile = get_profile(callback.from_user.id)

    await callback.message.answer(
        "Главное меню:",
        reply_markup=get_main_menu(bool(profile))
    )

@dp.callback_query(F.data == "edit_profile")
async def edit_profile_handler(
    callback: CallbackQuery,
    state: FSMContext
):
    await callback.answer()
    await state.clear()

    await callback.message.answer(
        "✏️ Что ты хочешь изменить в анкете?",
        reply_markup=get_edit_profile_menu()
    )


@dp.callback_query(F.data.startswith("edit:"))
async def choose_edit_field_handler(
    callback: CallbackQuery,
    state: FSMContext
):
    field = callback.data.split(":")[1]

    prompts = {
        "nickname": "Введи новый никнейм:",
        "age": "Введи новый возраст:",
        "city": "Введи новый город:",
        "interests": "Напиши новые интересы:",
        "bio": "Напиши новое описание о себе:"
    }

    if field not in [
        "nickname", "avatar", "age",
        "gender", "city", "interests", "bio"
    ]:
        await callback.answer("Неизвестное поле", show_alert=True)
        return

    await state.clear()
    await state.update_data(edit_field=field)

    if field == "avatar":
        await state.set_state(EditProfile.waiting_value)
        await callback.message.answer(
            "Выбери новый аватар:",
            reply_markup=get_avatar_keyboard()
        )

    elif field == "gender":
        await state.set_state(EditProfile.waiting_value)
        await callback.message.answer(
            "Выбери новый пол:",
            reply_markup=get_gender_keyboard()
        )

    else:
        await state.set_state(EditProfile.waiting_value)
        await callback.message.answer(prompts[field])

    await callback.answer()



@dp.callback_query(F.data == "toggle_notifications")
async def toggle_notifications_handler(callback: CallbackQuery):
    profile = get_profile(callback.from_user.id)

    if not profile:
        await callback.answer("Анкета не найдена!", show_alert=True)
        return

    new_status = 0 if profile["notifications"] else 1

    update_profile(
        callback.from_user.id,
        notifications=new_status
    )

    profile = get_profile(callback.from_user.id)

    await callback.answer(
        "Уведомления включены!" if new_status else "Уведомления выключены!"
    )

    await callback.message.edit_reply_markup(
        reply_markup=get_settings_menu(profile)
    )

# УДАЛЕНИЕ АНКЕТЫ

@dp.callback_query(F.data == "delete_profile")
async def delete_profile_handler(callback: CallbackQuery):
    await callback.answer()

    await callback.message.answer(
        "⚠️ Ты действительно хочешь удалить свою анкету?\n\n"
        "Это действие нельзя отменить.",
        reply_markup=get_delete_confirmation_menu()
    )


@dp.callback_query(F.data == "confirm_delete")
async def confirm_delete_handler(callback: CallbackQuery):
    profile = get_profile(callback.from_user.id)

    if not profile:
        await callback.answer("Анкета уже удалена!", show_alert=True)
        return

    delete_profile(callback.from_user.id)

    await callback.answer("Анкета удалена!")

    await callback.message.answer(
        "Твоя анкета удалена. 🗑\n\n"
        "Если захочешь вернуться, можешь создать новую.",
        reply_markup=get_main_menu(False)
    )


@dp.callback_query(F.data == "cancel_delete")
async def cancel_delete_handler(callback: CallbackQuery):
    await callback.answer("Удаление отменено.")

    profile = get_profile(callback.from_user.id)

    await callback.message.answer(
        "Анкета сохранена.",
        reply_markup=get_settings_menu(profile)
    )


# СОХРАНЕНИЕ ИЗМЕНЕНИЙ ТЕКСТОВЫХ ПОЛЕЙ

@dp.message(EditProfile.waiting_value)
async def save_edited_text_handler(
    message: Message,
    state: FSMContext
):
    data = await state.get_data()
    field = data.get("edit_field")

    value = message.text.strip() if message.text else ""

    if not value:
        await message.answer("Отправь текстовое значение.")
        return

    if field == "nickname":
        if len(value) < 2 or len(value) > 20:
            await message.answer(
                "Ник должен содержать от 2 до 20 символов."
            )
            return

    elif field == "age":
        try:
            value = int(value)
        except ValueError:
            await message.answer("Возраст нужно указать числом.")
            return

        if value < 13 or value > 99:
            await message.answer("Укажи возраст от 13 до 99 лет.")
            return

    elif field == "city" and len(value) > 50:
        await message.answer("Название города слишком длинное.")
        return

    elif field == "interests" and len(value) > 200:
        await message.answer("Интересы должны быть не длиннее 200 символов.")
        return

    elif field == "bio" and len(value) > 500:
        await message.answer("Описание должно быть не длиннее 500 символов.")
        return

    if field not in [
        "nickname", "age", "city", "interests", "bio"
    ]:
        await message.answer("Не удалось определить поле.")
        return

    update_profile(
        message.from_user.id,
        **{field: value}
    )

    await state.clear()

    await message.answer(
        "Изменения сохранены! ✅",
        reply_markup=get_edit_profile_menu()
    )

# СОХРАНЕНИЕ ИЗМЕНЕНИЙ АВАТАРА И ПОЛА

@dp.callback_query(
    EditProfile.waiting_value,
    F.data.startswith("avatar:")
)
async def save_edited_avatar_handler(
    callback: CallbackQuery,
    state: FSMContext
):
    avatar_key = callback.data.split(":")[1]
    avatar = AVATARS.get(avatar_key)

    if not avatar:
        await callback.answer("Неизвестный аватар", show_alert=True)
        return

    update_profile(
        callback.from_user.id,
        avatar=avatar
    )

    await state.clear()
    await callback.answer("Аватар обновлён!")

    await callback.message.answer(
        "Аватар успешно изменён! ✅",
        reply_markup=get_edit_profile_menu()
    )


@dp.callback_query(
    EditProfile.waiting_value,
    F.data.startswith("gender:")
)
async def save_edited_gender_handler(
    callback: CallbackQuery,
    state: FSMContext
):
    gender = callback.data.split(":")[1]

    if gender not in ["male", "female"]:
        await callback.answer("Неизвестный вариант", show_alert=True)
        return

    update_profile(
        callback.from_user.id,
        gender=gender
    )

    await state.clear()
    await callback.answer("Пол обновлён!")

    await callback.message.answer(
        "Пол успешно изменён! ✅",
        reply_markup=get_edit_profile_menu()
    )

# ОТМЕНА РЕГИСТРАЦИИ

@dp.message(Command("cancel"))
async def cancel_handler(message: Message, state: FSMContext):

    await state.clear()

    profile = get_profile(message.from_user.id)

    await message.answer(
        "Регистрация отменена.",
        reply_markup=get_main_menu(bool(profile))
    )



# ЗАПУСК

async def main():

    init_db()

    runner = await start_web_server()

    try:
        print("ANON запущен!", flush=True)
        await dp.start_polling(bot)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
