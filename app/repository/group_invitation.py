from datetime import UTC, datetime
from sqlmodel import select, and_

from app.models.group_invitation import GroupInvitation


class GroupInvitationRepository:

    def __init__(self, session) -> None:
        self.session = session

    async def create(
        self,
        group_id,
        inviter_id: int,
        invitee_id: int,
        status: str = "pending",
    ) -> GroupInvitation:
        invitation = GroupInvitation(
            group_id=group_id,
            inviter_id=inviter_id,
            invitee_id=invitee_id,
            status=status,
        )
        self.session.add(invitation)
        await self.session.flush()
        await self.session.refresh(invitation)
        return invitation

    async def get_by_id(self, invitation_id) -> GroupInvitation | None:
        statement = select(GroupInvitation).where(GroupInvitation.id == invitation_id)
        result = await self.session.exec(statement)
        return result.first()

    async def get_by_group_and_invitee(
        self,
        group_id,
        invitee_id: int,
    ) -> GroupInvitation | None:
        statement = select(GroupInvitation).where(
            and_(
                GroupInvitation.group_id == group_id,
                GroupInvitation.invitee_id == invitee_id,
            )
        )
        result = await self.session.exec(statement)
        return result.first()

    async def get_pending_by_invitee(self, invitee_id: int) -> list[GroupInvitation]:
        statement = select(GroupInvitation).where(
            and_(
                GroupInvitation.invitee_id == invitee_id,
                GroupInvitation.status == "pending",
            )
        ).order_by(GroupInvitation.created_at.desc())
        result = await self.session.exec(statement)
        return result.all()

    async def get_pending_by_group_and_invitee(
        self,
        group_id,
        invitee_id: int,
    ) -> GroupInvitation | None:
        statement = select(GroupInvitation).where(
            and_(
                GroupInvitation.group_id == group_id,
                GroupInvitation.invitee_id == invitee_id,
                GroupInvitation.status == "pending",
            )
        )
        result = await self.session.exec(statement)
        return result.first()

    async def update_status(
        self,
        invitation: GroupInvitation,
        status: str,
    ) -> GroupInvitation:
        invitation.status = status
        invitation.responded_at = datetime.now(UTC)
        self.session.add(invitation)
        await self.session.flush()
        await self.session.refresh(invitation)
        return invitation

    async def delete(self, invitation: GroupInvitation) -> None:
        await self.session.delete(invitation)
        await self.session.flush()
        await self.session.commit()
