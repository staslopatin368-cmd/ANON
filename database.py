import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).with_name("anon.db")


def get_connection():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db():
    with get_connection() as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS profiles (
                user_id INTEGER PRIMARY KEY,
                nickname TEXT NOT NULL,
                avatar TEXT,
                age INTEGER NOT NULL,
                gender TEXT NOT NULL,
                looking_for TEXT NOT NULL,
                city TEXT,
                interests TEXT,
                bio TEXT,
                notifications INTEGER NOT NULL DEFAULT 1,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)

        connection.execute("""
            CREATE TABLE IF NOT EXISTS likes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                from_user INTEGER NOT NULL,
                to_user INTEGER NOT NULL,
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(from_user, to_user)
            )
        """)


def get_profile(user_id):
    with get_connection() as connection:
        profile = connection.execute(
            "SELECT * FROM profiles WHERE user_id = ?",
            (user_id,)
        ).fetchone()

        return dict(profile) if profile else None


def save_profile(
    user_id,
    nickname,
    avatar,
    age,
    gender,
    looking_for,
    city=None,
    interests=None,
    bio=None
):
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO profiles (
                user_id, nickname, avatar, age,
                gender, looking_for, city, interests, bio
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                nickname = excluded.nickname,
                avatar = excluded.avatar,
                age = excluded.age,
                gender = excluded.gender,
                looking_for = excluded.looking_for,
                city = excluded.city,
                interests = excluded.interests,
                bio = excluded.bio
        """, (
            user_id, nickname, avatar, age,
            gender, looking_for, city, interests, bio
        ))


def update_profile(user_id, **fields):
    allowed_fields = {
        "nickname", "avatar", "age", "gender",
        "looking_for", "city", "interests",
        "bio", "notifications"
    }

    if not fields:
        return

    if not set(fields).issubset(allowed_fields):
        raise ValueError("Недопустимое поле анкеты")

    assignments = ", ".join(
        f"{field} = ?" for field in fields
    )
    values = list(fields.values())
    values.append(user_id)

    with get_connection() as connection:
        connection.execute(
            f"UPDATE profiles SET {assignments} WHERE user_id = ?",
            values
        )


def delete_profile(user_id):
    with get_connection() as connection:
        connection.execute(
            "DELETE FROM profiles WHERE user_id = ?",
            (user_id,)
        )


def get_matching_profiles(user_id):
    user = get_profile(user_id)

    if not user:
        return []

    age = user["age"]

    # Определяем возрастной диапазон
    if age < 18:
        min_age = max(12, age - 2)
        max_age = min(17, age + 2)
    else:
        min_age = max(18, age - 2)
        max_age = age + 2

    # Определяем пол, который ищет кандидат
    looking_for = user["looking_for"]

    with get_connection() as connection:
        profiles = connection.execute("""
            SELECT *
            FROM profiles
            WHERE user_id != ?
            AND age BETWEEN ? AND ?
            AND gender = ?
        """, (
            user_id,
            min_age,
            max_age,
            looking_for
        )).fetchall()

        # Оставляем только взаимно подходящие анкеты
        matching_profiles = []

        for profile in profiles:
            profile = dict(profile)

            if profile["looking_for"] == user["gender"]:
                matching_profiles.append(profile)

        return matching_profiles


def add_like(from_user, to_user):
    with get_connection() as connection:
        connection.execute("""
            INSERT OR IGNORE INTO likes (from_user, to_user)
            VALUES (?, ?)
        """, (from_user, to_user))


def is_mutual_like(user1, user2):
    with get_connection() as connection:
        result = connection.execute("""
            SELECT 1 FROM likes
            WHERE from_user = ? AND to_user = ?
        """, (user2, user1)).fetchone()

        return result is not None