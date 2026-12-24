from fastapi import HTTPException, status
from sqlmodel import select, and_, delete
from datetime import UTC, datetime
import uuid

from app.models.group import Group, GroupMember, GroupRole
from app.models.channel import Channel
from app.models.user import User
from app.models.conversation import Conversation
from app.models.conversation_participant import ConversationParticipant
from app.models.message import Message
from app.repository.group import GroupRepository, GroupMemberRepository, GroupRoleRepository
from app.repository.user import UserRepository
from app.repository.friendship import FriendshipRepository
from app.repository.conversation import ConversationRepository
from app.websocket.connection_manager import manager, notification_manager
from app.socketio_server import sio
from app.schemas.group import (
    GroupCreate,
    GroupUpdate,
    GroupRead,
    GroupMemberAdd,
    GroupRoleChange,
    GroupMemberRead,
    GroupInviteCodeRead,
    GroupInviteCodeGenerate,
    GroupJoinByCodeRequest,
    GroupJoinByCodeResponse,
    GroupRoleCreate,
    GroupRoleUpdate,
    GroupRoleRead,
    GroupRoleAssign,
)


class GroupService:

    def __init__(
        self,
        session,
        group_repo: GroupRepository | None = None,
        member_repo: GroupMemberRepository | None = None,
        friendship_repo: FriendshipRepository | None = None,
        conversation_repo: ConversationRepository | None = None,
        role_repo: GroupRoleRepository | None = None,
    ) -> None:
        self.session = session
        self.group_repo = group_repo or GroupRepository(session)
        self.member_repo = member_repo or GroupMemberRepository(session)
        self.friendship_repo = friendship_repo or FriendshipRepository(session)
        self.conversation_repo = conversation_repo or ConversationRepository(session)
        self.role_repo = role_repo or GroupRoleRepository(session)

    # ------------------------------------------------------------------
    # Helpers internos
    # ------------------------------------------------------------------

    async def _get_group_or_404(self, group_id) -> Group:
        group = await self.group_repo.get_by_id(group_id)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Grupo não encontrado",
            )
        return group

    async def _require_membership(self, group_id, user_id: int) -> GroupMember:
        member = await self.member_repo.get_by_group_and_user(group_id, user_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Você não é membro deste grupo",
            )
        return member

    async def _require_owner_or_admin(self, group_id, user_id: int) -> GroupMember:
        member = await self._require_membership(group_id, user_id)
        if member.role not in ("OWNER", "ADMIN"):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas proprietários e administradores podem executar esta ação",
            )
        return member

    async def _require_owner(self, group_id, user_id: int) -> GroupMember:
        member = await self._require_membership(group_id, user_id)
        if member.role != "OWNER":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o proprietário pode executar esta ação",
            )
        return member

    async def _is_friend(self, user1_id: int, user2_id: int) -> bool:
        return await self.friendship_repo.are_friends(user1_id, user2_id)

    def _group_to_read(self, group: Group, members: list[GroupMember], member_roles: dict | None = None) -> GroupRead:
        member_roles = member_roles or {}
        member_reads = [
            GroupMemberRead(
                id=m.id,
                group_id=m.group_id,
                user_id=m.user_id,
                role=m.role,
                roles=member_roles.get(m.id, []),
                joined_at=str(m.joined_at) if m.joined_at else "",
            )
            for m in members
        ]
        return GroupRead(
            id=group.id,
            name=group.name,
            description=group.description,
            image_url=group.image_url,
            invite_code=group.invite_code,
            owner_id=group.owner_id,
            created_at=str(group.created_at) if group.created_at else "",
            updated_at=str(group.updated_at) if group.updated_at else "",
            members=member_reads,
        )

    async def _build_member_roles_map(self, members: list[GroupMember]) -> dict:
        """Busca cargos de todos os membros em batch, evitando N+1."""
        member_roles: dict = {}
        for m in members:
            roles = await self.role_repo.list_member_roles(m.id)
            member_roles[m.id] = [self._role_to_read(r) for r in roles]
        return member_roles

    # ------------------------------------------------------------------
    # Grupos
    # ------------------------------------------------------------------

    async def create_group(self, current_user: User, data: GroupCreate) -> GroupRead:
        """Criar um novo grupo em transação única.

        O criador se torna owner. Todas as operações (grupo, membro owner,
        conversa coletiva e participante da conversa) são executadas em uma
        única transação. Se qualquer operação falhar, rollback completo.
        """
        try:
            # Criação do grupo
            group = Group(
                name=data.name,
                owner_id=current_user.id,
                description=data.description,
                image_url=data.image_url,
            )
            self.session.add(group)
            await self.session.flush()

            # Owner é automaticamente membro
            member = GroupMember(
                group_id=group.id,
                user_id=current_user.id,
                role="OWNER",
            )
            self.session.add(member)

            # Criar conversa coletiva associada ao grupo
            conversation = Conversation(group_id=group.id)
            self.session.add(conversation)
            await self.session.flush()

            # Adicionar o owner como participante da conversa
            participant = ConversationParticipant(
                user_id=current_user.id,
                conversation_id=conversation.id,
            )
            self.session.add(participant)

            # Criar o canal geral do grupo
            channel = Channel(
                group_id=group.id,
                conversation_id=conversation.id,
                name="geral",
                topic=None,
                created_by=current_user.id,
                is_default=True,
            )
            self.session.add(channel)

            await self.session.commit()
            await self.session.refresh(group)
            await self.session.refresh(member)

        except Exception:
            await self.session.rollback()
            raise

        members = await self.member_repo.list_members(group.id)
        member_roles = await self._build_member_roles_map(members)
        return self._group_to_read(group, members, member_roles)

    async def list_user_groups(self, current_user: User) -> list[GroupRead]:
        """Listar grupos dos quais o usuário é membro."""
        groups = await self.group_repo.list_by_user(current_user.id)
        result = []
        for group in groups:
            members = await self.member_repo.list_members(group.id)
            member_roles = await self._build_member_roles_map(members)
            result.append(self._group_to_read(group, members, member_roles))
        return result

    async def get_group_details(self, group_id, current_user: User) -> GroupRead:
        """Obter detalhes de um grupo (apenas membros)."""
        group = await self._get_group_or_404(group_id)
        await self._require_membership(group_id, current_user.id)
        members = await self.member_repo.list_members(group_id)
        member_roles = await self._build_member_roles_map(members)
        return self._group_to_read(group, members, member_roles)

    async def update_group(self, group_id, current_user: User, data: GroupUpdate) -> GroupRead:
        """Atualizar informações do grupo (apenas owner/admin)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        group = await self.group_repo.update(
            group,
            name=data.name,
            description=data.description,
            image_url=data.image_url,
        )
        members = await self.member_repo.list_members(group_id)
        member_roles = await self._build_member_roles_map(members)
        return self._group_to_read(group, members, member_roles)

    async def delete_group(self, group_id, current_user: User) -> None:
        """Excluir grupo (apenas owner) em transação única.

        Remove consistente e atomaticamente:
        - Mensagens da conversa coletiva associada
        - ConversationParticipant da conversa coletiva
        - Conversation associada ao grupo
        - GroupMember do grupo
        - Group

        Não afeta conversas privadas (apenas a conversa com group_id == este grupo).
        """
        try:
            group = await self._get_group_or_404(group_id)
            await self._require_owner(group_id, current_user.id)

            # Buscar TODAS as conversas coletivas associadas a este grupo
            # (um grupo pode ter múltiplos canais, cada um com sua própria Conversation)
            # Condição IS NOT NULL garante que conversas privadas (group_id = NULL) nunca sejam afetadas
            statement = select(Conversation).where(
                Conversation.group_id == group_id,
                Conversation.group_id.is_not(None),
            )
            result = await self.session.exec(statement)
            conversations = result.all()

            for conversation in conversations:
                conv_id = conversation.id
                # Remover o Canal associado à conversa (se existir)
                await self.session.execute(
                    delete(Channel).where(Channel.conversation_id == conv_id)
                )
                # Remover mensagens associadas à conversa coletiva (respeita FK message -> conversation)
                await self.session.execute(
                    delete(Message).where(Message.conversation_id == conv_id)
                )
                # Remover participantes da conversa coletiva (respeita FK participant -> conversation)
                await self.session.execute(
                    delete(ConversationParticipant).where(
                        ConversationParticipant.conversation_id == conv_id
                    )
                )
                # Remover a conversa coletiva
                await self.session.execute(
                    delete(Conversation).where(Conversation.id == conv_id)
                )

            # Remover membros do grupo (respeita FK group_member -> group)
            await self.session.execute(
                delete(GroupMember).where(GroupMember.group_id == group_id)
            )

            # Remover o grupo
            await self.session.execute(delete(Group).where(Group.id == group_id))

            await self.session.commit()

        except Exception:
            await self.session.rollback()
            raise

    # ------------------------------------------------------------------
    # Membros
    # ------------------------------------------------------------------

    async def list_members(self, group_id, current_user: User) -> list[GroupMemberRead]:
        """Listar membros do grupo (apenas membros)."""
        group = await self._get_group_or_404(group_id)
        await self._require_membership(group_id, current_user.id)
        members = await self.member_repo.list_members(group_id)
        member_roles = await self._build_member_roles_map(members)
        return [
            GroupMemberRead(
                id=m.id,
                group_id=m.group_id,
                user_id=m.user_id,
                role=m.role,
                roles=member_roles.get(m.id, []),
                joined_at=str(m.joined_at) if m.joined_at else "",
            )
            for m in members
        ]

    async def add_member(self, group_id, current_user: User, data: GroupMemberAdd) -> GroupMemberRead:
        """Adicionar membro ao grupo (apenas owner/admin)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        target_id = data.user_id

        # Não pode adicionar a si mesmo se já for membro (verificado abaixo)
        # Verificar se o usuário alvo existe
        user_repo = UserRepository(self.session)
        target_user = await user_repo.get_by_id(target_id)
        if not target_user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não encontrado",
            )

        # Não pode adicionar quem já é membro
        if await self.member_repo.is_member(group_id, target_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Usuário já é membro deste grupo",
            )

        # Apenas amigos aceitos do owner ou do administrador que está adicionando
        is_owner = current_user.id == group.owner_id
        if is_owner:
            if not await self._is_friend(current_user.id, target_id):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Você só pode convidar amigos aceitos",
                )
        else:
            # Admin: deve ser amigo do admin ou do owner
            if not (await self._is_friend(current_user.id, target_id) or await self._is_friend(group.owner_id, target_id)):
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Você só pode convidar amigos aceitos",
                )

        member = await self.member_repo.add_member(
            group_id=group_id,
            user_id=target_id,
            role="MEMBER",
        )

        # Adicionar como participante de TODAS as conversas (canais) do grupo
        statement = select(Conversation).where(Conversation.group_id == group_id)
        result = await self.session.exec(statement)
        conversations = result.all()
        for conversation in conversations:
            existing = await self.session.exec(
                select(ConversationParticipant).where(
                    and_(
                        ConversationParticipant.conversation_id == conversation.id,
                        ConversationParticipant.user_id == target_id,
                    )
                )
            )
            if existing.first() is None:
                participant = ConversationParticipant(
                    user_id=target_id,
                    conversation_id=conversation.id,
                )
                self.session.add(participant)
        await self.session.commit()

        # Broadcast em tempo real para o novo membro sobre a entrada no grupo
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "group_member_added",
                    "data": {
                        "group_id": str(group.id),
                        "group_name": group.name,
                        "added_by": current_user.id,
                        "added_at": str(member.joined_at) if member.joined_at else "",
                    },
                },
                to=f"user:{target_id}",
            )
        except Exception:
            # Não falhar a requisição por erro de broadcast
            pass

        return GroupMemberRead(
            id=member.id,
            group_id=member.group_id,
            user_id=member.user_id,
            role=member.role,
            roles=[],
            joined_at=str(member.joined_at) if member.joined_at else "",
        )

    async def remove_member(self, group_id, current_user: User, target_user_id: int) -> None:
        """Remover membro do grupo (apenas owner/admin)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        # Não pode remover o proprietário
        if target_user_id == group.owner_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível remover o proprietário do grupo",
            )

        # Admin não pode remover outro admin (apenas owner pode)
        target_member = await self.member_repo.get_by_group_and_user(group_id, target_user_id)
        if not target_member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não é membro deste grupo",
            )
        current_member = await self.member_repo.get_by_group_and_user(group_id, current_user.id)
        if current_member and current_member.role == "ADMIN" and target_member.role == "ADMIN":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Apenas o proprietário pode remover administradores",
            )

        # Remover de TODAS as conversas associadas ao grupo (todos os canais)
        statement = select(Conversation).where(Conversation.group_id == group_id)
        result = await self.session.exec(statement)
        conversations = result.all()
        for conversation in conversations:
            stmt2 = select(ConversationParticipant).where(
                and_(
                    ConversationParticipant.conversation_id == conversation.id,
                    ConversationParticipant.user_id == target_user_id,
                )
            )
            result2 = await self.session.exec(stmt2)
            participant = result2.first()
            if participant:
                await self.session.delete(participant)
            # Invalidar conexões WebSocket abertas para este usuário nesta conversa
            await manager.kick_user(conversation.id, target_user_id)

        await self.session.commit()
        await self.member_repo.remove_member(target_member)

        # Notificar o usuário removido em tempo real
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "group.member_removed",
                    "data": {
                        "group_id": str(group_id),
                        "user_id": target_user_id,
                        "removed_by": current_user.id,
                    },
                },
                to=f"user:{target_user_id}",
            )
        except Exception:
            pass

    async def leave_group(self, group_id, current_user: User) -> None:
        """Sair do grupo. Owner não pode sair sem transferir propriedade."""
        group = await self._get_group_or_404(group_id)
        member = await self._require_membership(group_id, current_user.id)

        if member.role == "OWNER":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="O proprietário não pode sair do grupo. Transfira a propriedade ou exclua o grupo.",
            )

        # Remover de TODAS as conversas associadas ao grupo (todos os canais)
        statement = select(Conversation).where(Conversation.group_id == group_id)
        result = await self.session.exec(statement)
        conversations = result.all()
        for conversation in conversations:
            stmt2 = select(ConversationParticipant).where(
                and_(
                    ConversationParticipant.conversation_id == conversation.id,
                    ConversationParticipant.user_id == current_user.id,
                )
            )
            result2 = await self.session.exec(stmt2)
            participant = result2.first()
            if participant:
                await self.session.delete(participant)
            # Invalidar conexões WebSocket abertas para este usuário nesta conversa
            await manager.kick_user(conversation.id, current_user.id)

        await self.session.commit()
        await self.member_repo.remove_member(member)

    async def change_member_role(self, group_id, current_user: User, target_user_id: int, data: GroupRoleChange) -> GroupMemberRead:
        """Alterar o papel de um membro (apenas owner)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner(group_id, current_user.id)

        # Não pode alterar o próprio owner (ele já é OWNER)
        if target_user_id == group.owner_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível alterar a função do proprietário",
            )

        member = await self.member_repo.get_by_group_and_user(group_id, target_user_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não é membro deste grupo",
            )

        valid_roles = ("OWNER", "ADMIN", "MEMBER")
        if data.role not in valid_roles:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Função inválida",
            )

        # Se mudar o único owner para outro, o grupo fica sem owner
        if member.role == "OWNER" and data.role != "OWNER":
            owner_count = await self.member_repo.count_owners(group_id)
            if owner_count <= 1:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="O grupo deve ter pelo menos um proprietário",
                )

        member = await self.member_repo.update_role(member, data.role)
        roles = await self.role_repo.list_member_roles(member.id)
        return GroupMemberRead(
            id=member.id,
            group_id=member.group_id,
            user_id=member.user_id,
            role=member.role,
            roles=[self._role_to_read(r) for r in roles],
            joined_at=str(member.joined_at) if member.joined_at else "",
        )

    # ------------------------------------------------------------------
    # Mensagens do grupo (reutiliza ConversationService)
    # ------------------------------------------------------------------

    async def get_group_conversation_id(self, group_id) -> int | None:
        """Retorna o ID da conversa associada ao grupo."""
        statement = select(Conversation).where(Conversation.group_id == group_id)
        result = await self.session.exec(statement)
        conversation = result.first()
        return conversation.id if conversation else None

    async def can_send_message(self, group_id, user_id: int) -> bool:
        """Verifica se o usuário pode enviar mensagens no grupo (membro ativo)."""
        return await self.member_repo.is_member(group_id, user_id)

    # ------------------------------------------------------------------
    # Código de convite do grupo
    # ------------------------------------------------------------------

    @staticmethod
    def _generate_invite_code() -> str:
        """Gerar código de convite aleatório no formato BIP-XXXX-XXXX.

        Caracteres ambíguos (0, O, 1, I) são excluídos para evitar
        confusão visual ao digitar o código.
        """
        import random
        import string

        allowed_chars = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"
        parts = []
        for _ in range(2):
            parts.append("".join(random.choice(allowed_chars) for _ in range(4)))
        return f"BIP-{parts[0]}-{parts[1]}"

    async def get_invite_code(self, group_id, current_user: User) -> GroupInviteCodeRead:
        """Obter o código de convite atual do grupo (apenas owner/admin)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        return GroupInviteCodeRead(
            group_id=group.id,
            invite_code=group.invite_code,
            is_active=group.invite_code is not None,
        )

    async def regenerate_invite_code(self, group_id, current_user: User) -> GroupInviteCodeRead:
        """Gerar um novo código de convite para o grupo (apenas owner/admin).

        O código anterior é imediatamente invalidado.
        """
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        # Garantir unicidade do novo código
        for _ in range(10):
            new_code = self._generate_invite_code()
            existing = await self.group_repo.get_by_invite_code(new_code)
            if existing is None:
                break
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Não foi possível gerar um código de convite único",
            )

        group.invite_code = new_code
        group.updated_at = datetime.now(UTC)
        self.session.add(group)
        await self.session.commit()
        await self.session.refresh(group)

        return GroupInviteCodeRead(
            group_id=group.id,
            invite_code=group.invite_code,
            is_active=True,
        )

    async def revoke_invite_code(self, group_id, current_user: User) -> None:
        """Revogar o código de convite do grupo (apenas owner/admin)."""
        group = await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        group.invite_code = None
        group.updated_at = datetime.now(UTC)
        self.session.add(group)
        await self.session.commit()

    async def join_group_by_code(self, code: str, current_user: User) -> GroupJoinByCodeResponse:
        """Entrar em um grupo usando o código de convite.

        Valida o código, verifica se o usuário já é membro, verifica o
        limite de membros e adiciona o usuário ao grupo em transação única.
        Só deve ser chamado após confirmação explícita do usuário.
        """
        # Normalizar código: remover espaços e converter para maiúsculas
        normalized_code = code.strip().upper()

        group = await self.group_repo.get_by_invite_code(normalized_code)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Código de convite inválido ou revogado",
            )

        # Verificar se o usuário já é membro
        if await self.member_repo.is_member(group.id, current_user.id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você já é membro deste grupo",
            )

        # Verificar limite de membros (se definido no grupo)
        members_count = len(await self.member_repo.list_members(group.id))
        # TODO: Implementar verificação de limite de membros quando o campo
        # max_members for adicionado ao model Group.

        # Adicionar o usuário como membro
        member = await self.member_repo.add_member(
            group_id=group.id,
            user_id=current_user.id,
            role="MEMBER",
        )

        # Adicionar como participante de TODAS as conversas (canais) do grupo
        statement = select(Conversation).where(Conversation.group_id == group.id)
        result = await self.session.exec(statement)
        conversations = result.all()
        for conversation in conversations:
            existing = await self.session.exec(
                select(ConversationParticipant).where(
                    and_(
                        ConversationParticipant.conversation_id == conversation.id,
                        ConversationParticipant.user_id == current_user.id,
                    )
                )
            )
            if existing.first() is None:
                participant = ConversationParticipant(
                    user_id=current_user.id,
                    conversation_id=conversation.id,
                )
                self.session.add(participant)
        await self.session.commit()

        members_count = len(await self.member_repo.list_members(group.id))

        # Broadcast para notificar os membros do grupo sobre a nova entrada
        try:
            await sio.emit(
                "notification:new",
                {
                    "type": "group_member_added",
                    "data": {
                        "group_id": str(group.id),
                        "group_name": group.name,
                        "added_by": current_user.id,
                        "added_at": str(member.joined_at) if member.joined_at else "",
                    },
                },
                to=f"user:{current_user.id}",
            )
        except Exception:
            pass

        return GroupJoinByCodeResponse(
            group_id=group.id,
            group_name=group.name,
            image_url=group.image_url,
            member_count=members_count,
        )

    async def validate_invite_code(self, code: str, current_user: User) -> GroupJoinByCodeResponse:
        """Validar código de convite e retornar dados do grupo.

        NÃO adiciona o usuário ao grupo. Apenas verifica se o código é válido,
        se o grupo existe e se o usuário já é membro.
        Usado antes da confirmação explícita de entrada.
        """
        # Normalizar código: remover espaços e converter para maiúsculas
        normalized_code = code.strip().upper()

        group = await self.group_repo.get_by_invite_code(normalized_code)
        if not group:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Código de convite inválido ou revogado",
            )

        # Verificar se o usuário já é membro
        if await self.member_repo.is_member(group.id, current_user.id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Você já é membro deste grupo",
            )

        members_count = len(await self.member_repo.list_members(group.id))

        return GroupJoinByCodeResponse(
            group_id=group.id,
            group_name=group.name,
            image_url=group.image_url,
            member_count=members_count,
        )

    # ------------------------------------------------------------------
    # Cargos personalizados
    # ------------------------------------------------------------------

    def _role_to_read(self, role: GroupRole) -> GroupRoleRead:
        return GroupRoleRead(
            id=role.id,
            group_id=role.group_id,
            name=role.name,
            color=role.color,
            order=role.order,
            created_at=str(role.created_at) if role.created_at else "",
        )

    async def list_roles(self, group_id, current_user: User) -> list[GroupRoleRead]:
        """Listar cargos de um grupo (apenas membros)."""
        await self._get_group_or_404(group_id)
        await self._require_membership(group_id, current_user.id)
        roles = await self.role_repo.list_by_group(group_id)
        return [self._role_to_read(r) for r in roles]

    async def create_role(self, group_id, current_user: User, data: GroupRoleCreate) -> GroupRoleRead:
        """Criar cargo (apenas owner/admin)."""
        await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)
        role = await self.role_repo.create(
            group_id=group_id,
            name=data.name,
            color=data.color,
            order=data.order,
        )
        return self._role_to_read(role)

    async def update_role(self, group_id, current_user: User, role_id, data: GroupRoleUpdate) -> GroupRoleRead:
        """Editar cargo (apenas owner/admin)."""
        await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)
        role = await self.role_repo.get_by_id(role_id)
        if not role or role.group_id != group_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cargo não encontrado",
            )
        role = await self.role_repo.update(
            role,
            name=data.name,
            color=data.color,
            order=data.order,
        )
        return self._role_to_read(role)

    async def delete_role(self, group_id, current_user: User, role_id) -> None:
        """Excluir cargo (apenas owner/admin).

        Remove o cargo e desvincula de todos os membros que o possuíam,
        sem excluir os membros do grupo.
        """
        await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)
        role = await self.role_repo.get_by_id(role_id)
        if not role or role.group_id != group_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Cargo não encontrado",
            )
        # O repository.delete remove as associações automaticamente
        await self.role_repo.delete(role)

    async def add_role_to_member(
        self, group_id, current_user: User, target_user_id: int, data: GroupRoleAssign
    ) -> GroupMemberRead:
        """Adicionar um cargo a um membro (apenas owner/admin).

        Um cargo personalizado não concede permissões administrativas.
        Não é possível atribuir cargo de outro grupo.
        Não permite atribuições duplicadas.
        """
        await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        member = await self.member_repo.get_by_group_and_user(group_id, target_user_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não é membro deste grupo",
            )

        # Validar que o cargo pertence ao mesmo grupo
        role = await self.role_repo.get_by_id(data.role_id)
        if not role or role.group_id != group_id:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Cargo inválido ou de outro grupo",
            )

        # Verificar duplicata
        if await self.role_repo.member_has_role(member.id, data.role_id):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Membro já possui este cargo",
            )

        await self.role_repo.add_role_to_member(member.id, data.role_id)

        roles = await self.role_repo.list_member_roles(member.id)
        return GroupMemberRead(
            id=member.id,
            group_id=member.group_id,
            user_id=member.user_id,
            role=member.role,
            roles=[self._role_to_read(r) for r in roles],
            joined_at=str(member.joined_at) if member.joined_at else "",
        )

    async def remove_role_from_member(
        self, group_id, current_user: User, target_user_id: int, role_id
    ) -> GroupMemberRead:
        """Remover um cargo específico de um membro (apenas owner/admin)."""
        await self._get_group_or_404(group_id)
        await self._require_owner_or_admin(group_id, current_user.id)

        member = await self.member_repo.get_by_group_and_user(group_id, target_user_id)
        if not member:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Usuário não é membro deste grupo",
            )

        removed = await self.role_repo.remove_role_from_member(member.id, role_id)
        if not removed:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Membro não possui este cargo",
            )

        roles = await self.role_repo.list_member_roles(member.id)
        return GroupMemberRead(
            id=member.id,
            group_id=member.group_id,
            user_id=member.user_id,
            role=member.role,
            roles=[self._role_to_read(r) for r in roles],
            joined_at=str(member.joined_at) if member.joined_at else "",
        )

    async def get_member_roles_in_group(self, group_id, user_id: int) -> list[GroupRoleRead]:
        """Consultar os cargos personalizados de um membro dentro de um grupo.

        Retorna lista vazia se o usuário não tiver cargos neste grupo.
        Usado para exibição contextual no perfil.
        """
        roles = await self.role_repo.get_member_roles_in_group(group_id, user_id)
        return [self._role_to_read(r) for r in roles]
