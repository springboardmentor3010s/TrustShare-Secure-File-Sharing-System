
from typing import Literal

from pydantic import (
    BaseModel,
    EmailStr,
    Field,
    ConfigDict,
    model_validator
)


class UserRegister(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)

    account_type: Literal[
        "Individual User",
        "Organization User"
    ] = "Individual User"

    organization_name: str | None = Field(
        default=None,
        min_length=2,
        max_length=150
    )

    @model_validator(mode="after")
    def validate_organization_name(self):
        if self.account_type == "Organization User":
            organization_name = (
                self.organization_name or ""
            ).strip()

            if len(organization_name) < 2:
                raise ValueError(
                    "Organization name is required "
                    "for organization registration"
                )

            self.organization_name = organization_name
        else:
            self.organization_name = None

        return self


class UserLogin(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
