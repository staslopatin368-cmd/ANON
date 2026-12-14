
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
                profiles.bio
            FROM likes
            JOIN profiles
                ON profiles.user_id = likes.from_user
            WHERE likes.to_user = %s
              AND NOT EXISTS (
                  SELECT 1
                  FROM likes AS mutual
                  WHERE mutual.from_user = likes.to_user
                    AND mutual.to_user = likes.from_user
              )
              AND NOT EXISTS (
                  SELECT 1
                  FROM profile_skips
                  WHERE profile_skips.viewer_id = %s
                    AND profile_skips.profile_id = profiles.user_id
              )
            ORDER BY profiles.nickname
        """, (user_id, user_id)).fetchall()

        return [dict(like) for like in likes]