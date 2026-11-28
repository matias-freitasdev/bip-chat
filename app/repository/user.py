from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.user import User as UserDB


class UserRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, user: UserDB):

        self.session.add(user)
        await self.session.commit()
        await self.session.refresh(user)
        return user

    async def get_by_email(self, email: str):
        
        statement = select(UserDB).where(
            UserDB.email == email
        )
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_id(self, user_id: int):
        statement = select(UserDB).where(UserDB.id == user_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_username(self, username: str):
        statement = select(UserDB).where(UserDB.username == username)
        result = await self.session.exec(statement)
        return result.first()

    async def get_all(self):
        statement = select(UserDB)
        result = await self.session.exec(statement)
        return result.all()

    async def search_users(self, query: str, limit: int = 10):
        """Buscar usuários por username ou e-mail contendo o termo."""
        statement = select(UserDB).where(
            (UserDB.username.ilike(f"%{query}%")) | (UserDB.email.ilike(f"%{query}%"))
        ).limit(limit)
        result = await self.session.exec(statement)
        return result.all()