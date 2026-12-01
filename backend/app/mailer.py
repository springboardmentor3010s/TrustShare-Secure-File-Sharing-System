import os
from dotenv import load_dotenv
import secrets
import string
from typing import List
from pathlib import Path
from pathlib import Path
from fastapi_mail import ConnectionConfig, FastMail, MessageSchema, MessageType, NameEmail
from pydantic import BaseModel
from starlette.responses import JSONResponse

load_dotenv(Path(__file__).with_name(".env"))

class EmailSchema(BaseModel):
    email: List[NameEmail]


conf = ConnectionConfig(
    MAIL_USERNAME=os.getenv("MAIL_USERNAME"),
    MAIL_PASSWORD=os.getenv("MAIL_PASSWORD"),
    MAIL_FROM=os.getenv("MAIL_FROM"),
    MAIL_PORT=587,
    MAIL_SERVER="smtp-relay.brevo.com",
    MAIL_STARTTLS=True,
    MAIL_SSL_TLS=False,
    USE_CREDENTIALS=True,
    VALIDATE_CERTS=True,
)



def generate_otp():
    otp = ''.join(secrets.choice(string.digits) for _ in range(6))
    return otp

async def simple_send(email: str, otp):
    message = MessageSchema(
        subject="TrustShare - Email verification OTP",
        recipients=[email],
        body=f"""
        <h2> Trustshare Email Verification </h2>
        <p> your OTP is: </p>
        <h1> {otp} </h1>
        <p> This otp expires in 5 minutes </p>
        <p> Do not share this code with anyone </p>
        """,
        subtype=MessageType.html,
    )
    await FastMail(conf).send_message(message)
    return True