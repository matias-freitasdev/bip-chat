from sqlmodel import select, and_, or_
from sqlmodel.ext.asyncio.session import AsyncSession

from app.models.friendship import Friendship


class FriendshipRepository:

    def __init__(self, session: AsyncSession):
        self.session = session

    def _canonical_ids(self, user1_id: int, user2_id: int):
        """Retorna os IDs em ordem canônica (low, high)."""
        return (min(user1_id, user2_id), max(user1_id, user2_id))

    async def create(self, user_low_id: int, user_high_id: int, requester_id: int, addressee_id: int) -> Friendship:
        friendship = Friendship(
            user_low_id=user_low_id,
            user_high_id=user_high_id,
            requester_id=requester_id,
            addressee_id=addressee_id,
            status="pending",
        )
        self.session.add(friendship)
        await self.session.commit()
        await self.session.refresh(friendship)
        return friendship

    async def get_by_canonical_pair(self, user1_id: int, user2_id: int) -> Friendship | None:
        """Busca amizade pelo par canônico, independentemente de quem iniciou."""
        low, high = self._canonical_ids(user1_id, user2_id)
        statement = select(Friendship).where(
            and_(
                Friendship.user_low_id == low,
                Friendship.user_high_id == high,
            )
        )
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_id(self, friendship_id: int) -> Friendship | None:
        statement = select(Friendship).where(Friendship.id == friendship_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_requests_received(self, user_id: int) -> list[Friendship]:
        """Lista solicitações recebidas (pendentes) por um usuário."""
        statement = select(Friendship).where(
            and_(
                Friendship.addressee_id == user_id,
                Friendship.status == "pending",
            )
        )
        result = await self.session.exec(statement)
        return result.all()

    async def get_requests_sent(self, user_id: int) -> list[Friendship]:
        """Lista solicitações enviadas (pendentes) por um usuário."""
        statement = select(Friendship).where(
            and_(
                Friendship.requester_id == user_id,
                Friendship.status == "pending",
            )
        )
        result = await self.session.exec(statement)
        return result.all()

    async def get_friends(self, user_id: int) -> list[Friendship]:
        """Lista amizades aceitas de um usuário (em qualquer posição do par)."""
        statement = select(Friendship).where(
            and_(
                Friendship.status == "accepted",
                or_(
                    Friendship.user_low_id == user_id,
                    Friendship.user_high_id == user_id,
                ),
            )
        )
        result = await self.session.exec(statement)
        return result.all()

    async def get_status_between(self, user1_id: int, user2_id: int) -> Friendship | None:
        """Retorna a amizade entre dois usuários, se existir."""
        return await self.get_by_canonical_pair(user1_id, user2_id)

    async def update_status(self, friendship: Friendship, status: str) -> Friendship:
        friendship.status = status
        from datetime import UTC, datetime
        friendship.updated_at = datetime.now(UTC)
        self.session.add(friendship)
        await self.session.commit()
        await self.session.refresh(friendship)
        return friendship

    async def delete(self, friendship: Friendship) -> None:
        await self.session.delete(friendship)
        await self.session.commit()

    async def are_friends(self, user1_id: int, user2_id: int) -> bool:
        """Verifica se dois usuários são amigos (status accepted)."""
        friendship = await self.get_by_canonical_pair(user1_id, user2_id)
        return friendship is not None and friendship.status == "accepted"

    async def get_conversation_friendship(self, conversation_id: int) -> Friendship | None:
        """Busca amizade associada a uma conversa (por participants)."""
        # Este método é auxiliado pelo service que conhece a conversa
        return None
