from datetime import UTC, datetime
import uuid
from sqlalchemy import UniqueConstraint
from sqlmodel import Field, SQLModel


class Group(SQLModel, table=True):
    __tablename__ = "groups"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    name: str = Field(min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    image_url: str | None = Field(default=None, max_length=500)
    invite_code: str | None = Field(default=None, max_length=20, unique=True, index=True)
    owner_id: int | None = Field(default=None, foreign_key="users.id")
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class GroupRole(SQLModel, table=True):
    """Cargo personalizado dentro de um grupo.

    Cargos são independentes entre grupos e servem apenas para identificação
    e organização dos membros. Não concedem permissões administrativas
    (OWNER/ADMIN/MEMBER são papéis separados em GroupMember.role).
    """

    __tablename__ = "group_roles"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="groups.id", index=True)
    name: str = Field(min_length=1, max_length=50)
    color: str = Field(default="#6E6960", max_length=7)
    order: int = Field(default=0)
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class GroupMember(SQLModel, table=True):
    __tablename__ = "group_members"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    group_id: uuid.UUID = Field(foreign_key="groups.id")
    user_id: int = Field(foreign_key="users.id")
    role: str = Field(default="MEMBER", max_length=20)
    joined_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("group_id", "user_id", name="uq_group_member"),
    )


class GroupMemberRole(SQLModel, table=True):
    """Associação muitos-para-muitos entre membros e cargos personalizados.

    Permite que um membro tenha vários cargos simultaneamente.
    """

    __tablename__ = "group_member_roles"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    member_id: uuid.UUID = Field(foreign_key="group_members.id", index=True)
    role_id: uuid.UUID = Field(foreign_key="group_roles.id", index=True)
    assigned_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    __table_args__ = (
        UniqueConstraint("member_id", "role_id", name="uq_member_role"),
    )
