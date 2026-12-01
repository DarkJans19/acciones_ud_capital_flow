from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import InitErrorDetails

from acciones_ud.identity.domain import validation as rules


class PasswordResetIn(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)
    email: str

    @field_validator("email")
    @classmethod
    def valid_reset_email(cls, value: str) -> str:
        if not rules.valid_email(value):
            raise ValueError("Invalid email")
        return value


class PasswordResetAcceptedOut(BaseModel):
    status: Literal["accepted"]


class PasswordConfirmationIn(BaseModel):
    model_config = ConfigDict(extra="ignore", hide_input_in_errors=True)
    new_password: str = Field(repr=False, max_length=128)
    confirm_password: str = Field(repr=False, max_length=128)

    @field_validator("new_password")
    @classmethod
    def valid_new_password(cls, value: str) -> str:
        if not rules.valid_password(value):
            raise ValueError("Invalid new_password")
        return value

    @model_validator(mode="after")
    def passwords_match(self) -> "PasswordConfirmationIn":
        if self.new_password != self.confirm_password:
            raise ValidationError.from_exception_data(
                type(self).__name__,
                [
                    InitErrorDetails(
                        type="value_error",
                        loc=("confirm_password",),
                        input=None,
                        ctx={"error": ValueError("Passwords do not match")},
                    )
                ],
            )
        return self


class PasswordResetConfirmIn(PasswordConfirmationIn):
    token: str = Field(min_length=1, max_length=256, repr=False)


class PasswordChangeIn(PasswordConfirmationIn):
    current_password: str = Field(min_length=1, max_length=128, repr=False)
