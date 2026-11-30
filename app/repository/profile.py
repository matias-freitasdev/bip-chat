from datetime import UTC, datetime
from sqlmodel import select

from app.models.user import User as UserDB


class ProfileRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def get_by_id(self, user_id: int) -> UserDB | None:
        statement = select(UserDB).where(UserDB.id == user_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_username(self, username: str) -> UserDB | None:
        statement = select(UserDB).where(UserDB.username == username)
        result = await self.session.exec(statement)
        return result.first()

    async def update_profile(
        self,
        user: UserDB,
        display_name: str | None = None,
        bio: str | None = None,
        custom_status: str | None = None,
    ) -> UserDB:
        if display_name is not None:
            user.display_name = display_name
        if bio is not None:
            user.bio = bio
        if custom_status is not None:
            user.custom_status = custom_status
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update_avatar_url(self, user: UserDB, avatar_url: str | None) -> UserDB:
        user.avatar_url = avatar_url
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update_banner_url(self, user: UserDB, banner_url: str | None) -> UserDB:
        user.banner_url = banner_url
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update_frame_id(self, user: UserDB, frame_id: str | None) -> UserDB:
        user.frame_id = frame_id
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update_profile_color(self, user: UserDB, profile_color: str | None) -> UserDB:
        user.profile_color = profile_color
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def update_password(self, user: UserDB, hash_password: str) -> UserDB:
        user.hash_password = hash_password
        self.session.add(user)
        await self.session.flush()
        await self.session.commit()
        await self.session.refresh(user)
        return user
