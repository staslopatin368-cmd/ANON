
import os
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from dotenv import load_dotenv


load_dotenv(Path(__file__).with_name(".env"))


def get_connection():
    database_url = os.getenv("DATABASE_URL")

    if not database_url:
        raise ValueError("DATABASE_URL не найден в .env")

    return psycopg.connect(
        database_url,
        sslmode="require",
        row_factory=dict_row
    )


def init_db():
    with get_connection() as connection:
        result = connection.execute("""
            SELECT
                to_regclass('public.profiles') AS profiles,
                to_regclass('public.likes') AS likes
        """).fetchone()

        if not result["profiles"] or not result["likes"]:
            raise RuntimeError(
                "Таблицы profiles или likes не найдены в Supabase"
            )


def get_profile(user_id):
    with get_connection() as connection:
        profile = connection.execute(
            "SELECT * FROM profiles WHERE user_id = %s",
            (user_id,)
        ).fetchone()

        return dict(profile) if profile else None


def save_profile(
    user_id,
    nickname,
    avatar,
    age,
    gender,
    city=None,
    interests=None,
    bio=None
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO profiles (
                user_id, nickname, avatar, age,
                gender, city, interests, bio
            )
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            ON CONFLICT (user_id) DO UPDATE SET
                nickname = EXCLUDED.nickname,
                avatar = EXCLUDED.avatar,
                age = EXCLUDED.age,
                gender = EXCLUDED.gender,
                city = EXCLUDED.city,
                interests = EXCLUDED.interests,
                bio = EXCLUDED.bio
        """, (
            user_id, nickname, avatar, age,
            gender, city, interests, bio
        ))


def update_profile(user_id, **fields):
    allowed_fields = {
        "nickname", "avatar", "age", "gender",
        "city", "interests", "bio", "notifications"
    }

    if not fields:
        return

    if not set(fields).issubset(allowed_fields):
        raise ValueError("Недопустимое поле анкеты")

    assignments = ", ".join(
        f"{field} = %s" for field in fields
    )

    values = list(fields.values())
    values.append(user_id)

    with get_connection() as connection:
        connection.execute(
            f"UPDATE profiles SET {assignments} WHERE user_id = %s",
            values
        )


def delete_profile(user_id):
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM profiles WHERE user_id = %s",
            (user_id,)
        )



def get_matching_profiles(user_id):
    user = get_profile(user_id)

    if not user:
        return []

    age = user["age"]
    gender = user["gender"]

    if age < 18:
        min_age = max(12, age - 2)
        max_age = min(17, age + 2)
    else:
        min_age = max(18, age - 2)
        max_age = age + 2

    opposite_gender = "female" if gender == "male" else "male"

    with get_connection() as connection:
        profiles = connection.execute("""
            SELECT *
            FROM profiles
            WHERE user_id != %s
              AND age BETWEEN %s AND %s
              AND gender = %s
              AND NOT EXISTS (
                  SELECT 1
                  FROM likes
                  WHERE from_user = %s
                    AND to_user = profiles.user_id
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM profile_skips
                  WHERE viewer_id = %s
                    AND profile_id = profiles.user_id
              )
        """, (
            user_id,
            min_age,
            max_age,
            opposite_gender,
            user_id,
            user_id
        )).fetchall()

        matching_profiles = []

        for profile in profiles:
            profile = dict(profile)
            candidate_age = profile["age"]

            if candidate_age < 18:
                candidate_min_age = max(12, candidate_age - 2)
                candidate_max_age = min(17, candidate_age + 2)
            else:
                candidate_min_age = max(18, candidate_age - 2)
                candidate_max_age = candidate_age + 2

            if candidate_min_age <= age <= candidate_max_age:
                matching_profiles.append(profile)

        return matching_profiles


def add_like(from_user, to_user):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO likes (from_user, to_user)
            VALUES (%s, %s)
            ON CONFLICT (from_user, to_user) DO NOTHING
        """, (from_user, to_user))

def add_skip(viewer_id, profile_id):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO profile_skips (viewer_id, profile_id)
            VALUES (%s, %s)
            ON CONFLICT (viewer_id, profile_id) DO NOTHING
        """, (viewer_id, profile_id))

def is_mutual_like(user1, user2):
    with get_connection() as connection:
        result = connection.execute("""
            SELECT 1 FROM likes
            WHERE from_user = %s AND to_user = %s
        """, (user2, user1)).fetchone()

        return result is not None


def get_incoming_likes(user_id):
    with get_connection() as connection:
        likes = connection.execute("""
            SELECT
                profiles.user_id,
                profiles.nickname,
                profiles.avatar,
                profiles.age,
                profiles.city,
                profiles.interests,
                profiles.bio,
                EXISTS (
                    SELECT 1
                    FROM likes AS mutual
                    WHERE mutual.from_user = likes.to_user
                      AND mutual.to_user = likes.from_user
                ) AS mutual
            FROM likes
            JOIN profiles
                ON profiles.user_id = likes.from_user
            WHERE likes.to_user = %s
              AND NOT EXISTS (
                  SELECT 1
                  FROM profile_skips
                  WHERE profile_skips.viewer_id = %s
                    AND profile_skips.profile_id = profiles.user_id
              )
            ORDER BY profiles.nickname
        """, (user_id, user_id)).fetchall()

        return [dict(like) for like in likes]


def _are_chat_partners_eligible(connection, user1_id, user2_id):
    """Проверяет взаимный лайк и актуальную совместимость анкет."""

    profiles = connection.execute("""
        SELECT user_id, age, gender
        FROM profiles
        WHERE user_id IN (%s, %s)
    """, (user1_id, user2_id)).fetchall()

    if len(profiles) != 2:
        return False

    first = next(p for p in profiles if p["user_id"] == user1_id)
    second = next(p for p in profiles if p["user_id"] == user2_id)

    if first["gender"] == second["gender"]:
        return False

    def age_range(age):
        if age < 18:
            return max(12, age - 2), min(17, age + 2)
        return max(18, age - 2), age + 2

    first_min, first_max = age_range(first["age"])
    second_min, second_max = age_range(second["age"])

    if not first_min <= second["age"] <= first_max:
        return False

    if not second_min <= first["age"] <= second_max:
        return False

    mutual = connection.execute("""
        SELECT 1
        FROM likes
        WHERE from_user = %s AND to_user = %s
          AND EXISTS (
              SELECT 1
              FROM likes
              WHERE from_user = %s AND to_user = %s
          )
    """, (user1_id, user2_id, user2_id, user1_id)).fetchone()

    return mutual is not None


def create_chat_request(requester_id, recipient_id):
    """Создаёт приглашение при взаимном лайке."""

    if requester_id == recipient_id:
        return None

    user1_id = min(requester_id, recipient_id)
    user2_id = max(requester_id, recipient_id)

    with get_connection() as connection:
        if not _are_chat_partners_eligible(
            connection, requester_id, recipient_id
        ):
            return None

        existing_chat = connection.execute("""
            SELECT id FROM chats
            WHERE user1_id = %s AND user2_id = %s
        """, (user1_id, user2_id)).fetchone()

        if existing_chat:
            return None

        request = connection.execute("""
            INSERT INTO chat_requests (requester_id, recipient_id)
            VALUES (%s, %s)
            ON CONFLICT DO NOTHING
            RETURNING id
        """, (requester_id, recipient_id)).fetchone()

        return request["id"] if request else None


def get_incoming_chat_requests(user_id):
    """Возвращает входящие ожидающие приглашения."""

    with get_connection() as connection:
        requests = connection.execute("""
            SELECT
                chat_requests.id,
                chat_requests.requester_id,
                profiles.nickname,
                profiles.avatar,
                profiles.age,
                profiles.city
            FROM chat_requests
            JOIN profiles
                ON profiles.user_id = chat_requests.requester_id
            WHERE chat_requests.recipient_id = %s
              AND chat_requests.status = 'pending'
            ORDER BY chat_requests.created_at DESC
        """, (user_id,)).fetchall()

        return [dict(request) for request in requests]


def respond_chat_request(request_id, user_id, accept):
    """Принимает или отклоняет приглашение."""

    with get_connection() as connection:
        request = connection.execute("""
            SELECT id, requester_id, recipient_id
            FROM chat_requests
            WHERE id = %s
              AND recipient_id = %s
              AND status = 'pending'
            FOR UPDATE
        """, (request_id, user_id)).fetchone()

        if not request:
            return None

        requester_id = request["requester_id"]

        if not accept:
            connection.execute("""
                UPDATE chat_requests
                SET status = 'declined',
                    updated_at = NOW()
                WHERE id = %s
            """, (request_id,))

            return "declined"

        if not _are_chat_partners_eligible(
            connection, requester_id, user_id
        ):
            return None

        user1_id = min(requester_id, user_id)
        user2_id = max(requester_id, user_id)

        chat = connection.execute("""
            INSERT INTO chats (user1_id, user2_id)
            VALUES (%s, %s)
            ON CONFLICT (user1_id, user2_id) DO NOTHING
            RETURNING id
        """, (user1_id, user2_id)).fetchone()

        if not chat:
            chat = connection.execute("""
                SELECT id FROM chats
                WHERE user1_id = %s AND user2_id = %s
            """, (user1_id, user2_id)).fetchone()

        connection.execute("""
            UPDATE chat_requests
            SET status = 'accepted',
                updated_at = NOW()
            WHERE id = %s
        """, (request_id,))

        return chat["id"]


def get_user_chats(user_id):
    """Возвращает чаты пользователя."""

    with get_connection() as connection:
        chats = connection.execute("""
            SELECT
                chats.id AS chat_id,
                partner.user_id AS partner_id,
                partner.nickname AS partner_nickname,
                partner.avatar AS partner_avatar,
                (
                    SELECT content
                    FROM messages
                    WHERE messages.chat_id = chats.id
                    ORDER BY created_at DESC, id DESC
                    LIMIT 1
                ) AS last_message,
                chats.created_at::text AS created_at
            FROM chats
            JOIN profiles AS partner
                ON partner.user_id = CASE
                    WHEN chats.user1_id = %s
                    THEN chats.user2_id
                    ELSE chats.user1_id
                END
            WHERE chats.user1_id = %s OR chats.user2_id = %s
            ORDER BY chats.created_at DESC
        """, (user_id, user_id, user_id)).fetchall()

        return [dict(chat) for chat in chats]


def send_message(chat_id, sender_id, content):
    """Отправляет сообщение только участнику чата."""

    if not isinstance(content, str):
        return None

    content = content.strip()

    if not content or len(content) > 2000:
        return None

    with get_connection() as connection:
        participant = connection.execute("""
            SELECT 1
            FROM chats
            WHERE id = %s
              AND (user1_id = %s OR user2_id = %s)
        """, (chat_id, sender_id, sender_id)).fetchone()

        if not participant:
            return None

        message = connection.execute("""
            INSERT INTO messages (chat_id, sender_id, content)
            VALUES (%s, %s, %s)
            RETURNING id, chat_id, sender_id, content, created_at::text AS created_at
        """, (chat_id, sender_id, content)).fetchone()

        return dict(message)


def get_chat_messages(chat_id, user_id):
    """Возвращает сообщения только участнику чата."""

    with get_connection() as connection:
        participant = connection.execute("""
            SELECT 1
            FROM chats
            WHERE id = %s
              AND (user1_id = %s OR user2_id = %s)
        """, (chat_id, user_id, user_id)).fetchone()

        if not participant:
            return []

        messages = connection.execute("""
            SELECT id, chat_id, sender_id, content, created_at::text AS created_at
            FROM messages
            WHERE chat_id = %s
            ORDER BY created_at ASC, id ASC
        """, (chat_id,)).fetchall()

        return [dict(message) for message in messages]
