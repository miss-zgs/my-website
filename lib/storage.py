import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

DATA_DIR = Path(os.getcwd())
USERS_FILE = DATA_DIR / "users.json"
POSTS_FILE = DATA_DIR / "posts.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _gen_id() -> str:
    return str(int(time.time() * 1000))


class Storage:
    def __init__(self):
        self.users: list[dict] = []
        self.posts: list[dict] = []
        self.verifications: dict[str, dict] = {}
        self.initialized = False

    # -- Init / Persist --

    async def init(self):
        if self.initialized:
            return
        self.users = self._load_json(USERS_FILE)
        self.posts = self._load_json(POSTS_FILE)
        self.initialized = True

    @staticmethod
    def _load_json(filepath: Path) -> list:
        try:
            return json.loads(filepath.read_text(encoding="utf-8"))
        except (FileNotFoundError, json.JSONDecodeError):
            return []

    @staticmethod
    def _save_json(filepath: Path, data):
        filepath.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    async def _save_users(self):
        self._save_json(USERS_FILE, self.users)

    async def _save_posts(self):
        self._save_json(POSTS_FILE, self.posts)

    # -- Users --

    async def find_by_username(self, username: str) -> Optional[dict]:
        await self.init()
        return next((u for u in self.users if u.get("username") == username), None)

    async def find_by_email(self, email: str) -> Optional[dict]:
        await self.init()
        return next((u for u in self.users if u.get("email") == email), None)

    async def find_by_id(self, user_id: str) -> Optional[dict]:
        await self.init()
        return next((u for u in self.users if u.get("id") == user_id), None)

    async def create_user(self, user_data: dict) -> dict:
        await self.init()
        new_user = {"id": _gen_id(), **user_data, "createdAt": _now_iso(), "verified": False}
        self.users.append(new_user)
        await self._save_users()
        return new_user

    async def update_user(self, user_id: str, updates: dict) -> Optional[dict]:
        await self.init()
        for i, user in enumerate(self.users):
            if user.get("id") == user_id:
                self.users[i] = {**user, **updates}
                await self._save_users()
                return self.users[i]
        return None

    # -- Verification / Reset --

    async def set_verification_code(self, email: str, code: str):
        expires_at = time.time() * 1000 + 30 * 60 * 1000
        self.verifications[email] = {"code": code, "expiresAt": expires_at}

    async def get_verification_code(self, email: str) -> Optional[dict]:
        return self.verifications.get(email)

    async def delete_verification_code(self, email: str):
        self.verifications.pop(email, None)

    async def set_reset_token(self, email: str, token: str):
        expires_at = time.time() * 1000 + 60 * 60 * 1000
        self.verifications[f"reset:{token}"] = {"email": email, "expiresAt": expires_at}

    async def get_reset_token(self, token: str) -> Optional[dict]:
        return self.verifications.get(f"reset:{token}")

    async def delete_reset_token(self, token: str):
        self.verifications.pop(f"reset:{token}", None)

    # -- Posts --

    async def create_post(self, author_id: str, author_name: str, title: str, content: str) -> dict:
        await self.init()
        post = {
            "id": _gen_id(),
            "authorId": author_id,
            "authorName": author_name,
            "title": title,
            "content": content,
            "replies": [],
            "likes": [],
            "createdAt": _now_iso(),
        }
        self.posts.insert(0, post)
        await self._save_posts()
        return post

    async def get_posts(self, page: int = 1, page_size: int = 10, author_id: Optional[str] = None) -> dict:
        await self.init()
        source = self.posts
        if author_id:
            source = [p for p in source if p["authorId"] == author_id]
        total = len(source)
        start = (page - 1) * page_size
        items = source[start: start + page_size]
        return {"items": items, "total": total, "page": page, "pageSize": page_size}

    async def get_post(self, post_id: str) -> Optional[dict]:
        await self.init()
        return next((p for p in self.posts if p["id"] == post_id), None)

    async def delete_post(self, post_id: str, user_id: str) -> bool:
        await self.init()
        for i, post in enumerate(self.posts):
            if post["id"] == post_id and post["authorId"] == user_id:
                self.posts.pop(i)
                await self._save_posts()
                return True
        return False

    # -- Replies --

    async def add_reply(self, post_id: str, author_id: str, author_name: str, content: str) -> Optional[dict]:
        await self.init()
        post = await self.get_post(post_id)
        if not post:
            return None
        reply = {
            "id": _gen_id(),
            "authorId": author_id,
            "authorName": author_name,
            "content": content,
            "likes": [],
            "createdAt": _now_iso(),
        }
        post["replies"].append(reply)
        await self._save_posts()
        return reply

    async def delete_reply(self, post_id: str, reply_id: str, user_id: str) -> bool:
        await self.init()
        post = await self.get_post(post_id)
        if not post:
            return False
        for i, reply in enumerate(post["replies"]):
            if reply["id"] == reply_id and reply["authorId"] == user_id:
                post["replies"].pop(i)
                await self._save_posts()
                return True
        return False

    async def get_user_replies(self, user_id: str) -> list[dict]:
        await self.init()
        results = []
        for post in self.posts:
            for reply in post.get("replies", []):
                if reply["authorId"] == user_id:
                    results.append({**reply, "postId": post["id"], "postTitle": post["title"]})
        results.sort(key=lambda r: r["createdAt"], reverse=True)
        return results

    # -- Likes --

    async def toggle_post_like(self, post_id: str, user_id: str) -> Optional[dict]:
        await self.init()
        post = await self.get_post(post_id)
        if not post:
            return None
        if user_id in post["likes"]:
            post["likes"].remove(user_id)
            liked = False
        else:
            post["likes"].append(user_id)
            liked = True
        await self._save_posts()
        return {"liked": liked, "count": len(post["likes"])}

    async def toggle_reply_like(self, post_id: str, reply_id: str, user_id: str) -> Optional[dict]:
        await self.init()
        post = await self.get_post(post_id)
        if not post:
            return None
        for reply in post["replies"]:
            if reply["id"] == reply_id:
                if user_id in reply["likes"]:
                    reply["likes"].remove(user_id)
                    liked = False
                else:
                    reply["likes"].append(user_id)
                    liked = True
                await self._save_posts()
                return {"liked": liked, "count": len(reply["likes"])}
        return None


storage = Storage()
