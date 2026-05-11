import json
import os
import time
from pathlib import Path
from typing import Optional

USERS_FILE = Path(os.getcwd()) / "users.json"


class Storage:
    def __init__(self):
        self.users: list[dict] = []
        self.verifications: dict[str, dict] = {}
        self.initialized = False

    async def init(self):
        if self.initialized:
            return
        try:
            data = USERS_FILE.read_text(encoding="utf-8")
            self.users = json.loads(data)
        except (FileNotFoundError, json.JSONDecodeError):
            self.users = []
            await self._persist()
        self.initialized = True

    async def _persist(self):
        USERS_FILE.write_text(
            json.dumps(self.users, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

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
        from datetime import datetime, timezone

        new_user = {
            "id": str(int(time.time() * 1000)),
            **user_data,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "verified": False,
        }
        self.users.append(new_user)
        await self._persist()
        return new_user

    async def update_user(self, user_id: str, updates: dict) -> Optional[dict]:
        await self.init()
        for i, user in enumerate(self.users):
            if user.get("id") == user_id:
                self.users[i] = {**user, **updates}
                await self._persist()
                return self.users[i]
        return None

    async def set_verification_code(self, email: str, code: str):
        expires_at = time.time() * 1000 + 30 * 60 * 1000  # 30 minutes
        self.verifications[email] = {"code": code, "expiresAt": expires_at}

    async def get_verification_code(self, email: str) -> Optional[dict]:
        return self.verifications.get(email)

    async def delete_verification_code(self, email: str):
        self.verifications.pop(email, None)

    async def set_reset_token(self, email: str, token: str):
        expires_at = time.time() * 1000 + 60 * 60 * 1000  # 1 hour
        self.verifications[f"reset:{token}"] = {"email": email, "expiresAt": expires_at}

    async def get_reset_token(self, token: str) -> Optional[dict]:
        return self.verifications.get(f"reset:{token}")

    async def delete_reset_token(self, token: str):
        self.verifications.pop(f"reset:{token}", None)


storage = Storage()
