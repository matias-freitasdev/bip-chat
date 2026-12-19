from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.oauth_identity import OAuthIdentity


class OAuthIdentityRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create(self, identity: OAuthIdentity) -> OAuthIdentity:
        self.session.add(identity)
        await self.session.commit()
        await self.session.refresh(identity)
        return identity

    async def get_by_provider_subject(
        self,
        provider: str,
        provider_subject: str,
    ) -> OAuthIdentity | None:
        statement = select(OAuthIdentity).where(
            OAuthIdentity.provider == provider,
            OAuthIdentity.provider_subject == provider_subject,
        )
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_user_and_provider(
        self,
        user_id: int,
        provider: str,
    ) -> OAuthIdentity | None:
        statement = select(OAuthIdentity).where(
            OAuthIdentity.user_id == user_id,
            OAuthIdentity.provider == provider,
        )
        result = await self.session.exec(statement)
        return result.first()
