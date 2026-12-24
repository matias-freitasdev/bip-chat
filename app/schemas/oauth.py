from pydantic import BaseModel, Field


class OAuthExchangeRequest(BaseModel):
    code: str = Field(min_length=1, max_length=512)
