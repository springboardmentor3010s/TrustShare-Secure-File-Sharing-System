
from security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_access_token
)

password = "TrustShareTest123!"

# Test password hashing
hashed = hash_password(password)

print("Password hashing:", hashed != password)
print("Password verification:", verify_password(password, hashed))
print("Wrong password rejection:", not verify_password("WrongPassword", hashed))

# Test JWT
token = create_access_token(1, ["File Owner"])
decoded = decode_access_token(token)

print("JWT generation:", bool(token))
print("JWT user ID:", decoded["sub"])
print("JWT role:", decoded["roles"])
