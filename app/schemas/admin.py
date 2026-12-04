from pydantic import BaseModel


class TocTocRequest(BaseModel):
    username: str


class TocTocResponse(BaseModel):
    status: str
    message: str


class AdminUserSearchResult(BaseModel):
    id: int
    username: str
    display_name: str | None = None
    is_online: bool = False
