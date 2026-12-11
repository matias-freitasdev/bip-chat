"""Testes das validações de entrada relacionadas ao XSS.

A proteção principal é o escape na renderização; estas validações são
defesa em profundidade e não devem bloquear texto legítimo.
"""

import pytest
from pydantic import ValidationError

from app.schemas.channel import ChannelCategoryCreate
from app.schemas.profile import ProfileUpdate
from app.schemas.user import CreateUser


def _create_user(**overrides):
    data = {
        "username": "usuario_normal",
        "email": "normal@test.com",
        "password": "Str0ng!Pass",
    }
    data.update(overrides)
    return CreateUser(**data)


def test_username_normal_is_accepted():
    assert _create_user().username == "usuario_normal"
    # Nomes existentes com espaços/acentos continuam aceitos.
    assert _create_user(username="Usuário Teste").username == "Usuário Teste"


@pytest.mark.parametrize(
    "username",
    ["<script>", "a<img src=x>", "linha\x00nula", "quebra\nlinha"],
)
def test_username_with_markup_or_control_chars_is_rejected(username):
    with pytest.raises(ValidationError):
        _create_user(username=username)


def test_profile_display_name_keeps_free_text():
    # Decisão deliberada: <, > e & são permitidos; o render escapa.
    profile = ProfileUpdate(display_name="<b>Ana</b> & Cia", bio="<script>x</script>")
    assert profile.display_name == "<b>Ana</b> & Cia"
    assert profile.bio == "<script>x</script>"


def test_category_color_must_be_hex():
    valid = ChannelCategoryCreate(name="Geral", color="#3B7A57")
    assert valid.color == "#3B7A57"

    with pytest.raises(ValidationError):
        ChannelCategoryCreate(name="Geral", color="red; background:url(x)")
