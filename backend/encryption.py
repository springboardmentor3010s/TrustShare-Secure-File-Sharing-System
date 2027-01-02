import base64
import binascii
import json
import os
import re

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM


ENCRYPTION_VERSION = "aes-256-gcm-v1"
WRAPPED_KEY_MAGIC = b"TSKW\x01"
KEY_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,16}$")


class EncryptionConfigurationError(RuntimeError):
    pass


class FileEncryptionError(RuntimeError):
    pass


def _validate_key_id(key_id: str) -> str:
    if not KEY_ID_PATTERN.fullmatch(key_id):
        raise EncryptionConfigurationError(
            "Encryption key IDs must contain 1 to 16 letters, numbers, underscores, or hyphens"
        )
    return key_id


def _decode_key(value: str, allow_raw: bool = False) -> bytes:
    try:
        padded_key = value + "=" * (-len(value) % 4)
        decoded_key = base64.b64decode(
            padded_key.encode("ascii"),
            altchars=b"-_",
            validate=True
        )
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        if allow_raw and len(value.encode("utf-8")) == 32:
            return value.encode("utf-8")
        raise EncryptionConfigurationError(
            "Encryption keys must be valid base64-encoded 32-byte keys"
        ) from exc

    if len(decoded_key) == 32:
        return decoded_key
    if allow_raw and len(value.encode("utf-8")) == 32:
        return value.encode("utf-8")
    raise EncryptionConfigurationError(
        "Encryption keys must contain exactly 32 bytes"
    )


def _load_keyring() -> tuple[dict[str, bytes], str, str]:
    legacy_key_id = _validate_key_id(
        os.getenv("FILE_ENCRYPTION_LEGACY_KEY_ID", "legacy")
    )
    serialized_keyring = os.getenv("FILE_ENCRYPTION_KEYS")

    if serialized_keyring:
        try:
            configured_keyring = json.loads(serialized_keyring)
        except json.JSONDecodeError as exc:
            raise EncryptionConfigurationError(
                "FILE_ENCRYPTION_KEYS must be a JSON object of key IDs to base64 keys"
            ) from exc

        if not isinstance(configured_keyring, dict) or not configured_keyring:
            raise EncryptionConfigurationError(
                "FILE_ENCRYPTION_KEYS must be a non-empty JSON object"
            )

        keyring = {}
        for key_id, value in configured_keyring.items():
            if not isinstance(key_id, str) or not isinstance(value, str):
                raise EncryptionConfigurationError(
                    "FILE_ENCRYPTION_KEYS must map string IDs to base64 strings"
                )
            keyring[_validate_key_id(key_id)] = _decode_key(value)

        legacy_value = os.getenv("FILE_ENCRYPTION_KEY")
        if legacy_value and legacy_key_id not in keyring:
            keyring[legacy_key_id] = _decode_key(legacy_value, allow_raw=True)

        active_key_id = os.getenv("FILE_ENCRYPTION_ACTIVE_KEY_ID")
        if not active_key_id:
            raise EncryptionConfigurationError(
                "FILE_ENCRYPTION_ACTIVE_KEY_ID is required when using FILE_ENCRYPTION_KEYS"
            )
        active_key_id = _validate_key_id(active_key_id)
        if active_key_id not in keyring:
            raise EncryptionConfigurationError(
                "FILE_ENCRYPTION_ACTIVE_KEY_ID is not present in FILE_ENCRYPTION_KEYS"
            )
        return keyring, active_key_id, legacy_key_id

    legacy_value = os.getenv("FILE_ENCRYPTION_KEY")
    if not legacy_value:
        raise EncryptionConfigurationError(
            "FILE_ENCRYPTION_KEY or FILE_ENCRYPTION_KEYS is required"
        )
    return {
        legacy_key_id: _decode_key(legacy_value, allow_raw=True)
    }, legacy_key_id, legacy_key_id


def current_encryption_version() -> str:
    _, active_key_id, _ = _load_keyring()
    return f"{ENCRYPTION_VERSION}:{active_key_id}"


def active_encryption_key_id() -> str:
    return _load_keyring()[1]


def configured_encryption_key_ids() -> list[str]:
    return sorted(_load_keyring()[0])


def _key_id_for_version(
    encryption_version: str,
    keyring: dict[str, bytes],
    legacy_key_id: str
) -> str:
    if encryption_version == ENCRYPTION_VERSION:
        key_id = legacy_key_id
    elif encryption_version.startswith(ENCRYPTION_VERSION + ":"):
        key_id = encryption_version[len(ENCRYPTION_VERSION) + 1:]
        _validate_key_id(key_id)
    else:
        raise FileEncryptionError("Unsupported file encryption version")

    if key_id not in keyring:
        raise EncryptionConfigurationError(
            f"Encryption key ID '{key_id}' is not configured"
        )
    return key_id


def validate_encryption_version(encryption_version: str) -> None:
    keyring, _, legacy_key_id = _load_keyring()
    _key_id_for_version(encryption_version, keyring, legacy_key_id)


def _key_aad(file_id: int, owner_id: int, key_id: str | None = None) -> bytes:
    aad = f"trustshare:{ENCRYPTION_VERSION}:key:{owner_id}:{file_id}"
    if key_id is not None:
        aad += f":{key_id}"
    return aad.encode("ascii")


def _file_aad(file_id: int, owner_id: int) -> bytes:
    return f"trustshare:{ENCRYPTION_VERSION}:file:{owner_id}:{file_id}".encode("ascii")


def _wrap_data_key(
    data_key: bytes,
    master_key: bytes,
    key_id: str,
    file_id: int,
    owner_id: int
) -> bytes:
    key_id_bytes = key_id.encode("ascii")
    nonce = os.urandom(12)
    ciphertext = AESGCM(master_key).encrypt(
        nonce,
        data_key,
        _key_aad(file_id, owner_id, key_id)
    )
    return WRAPPED_KEY_MAGIC + bytes([len(key_id_bytes)]) + key_id_bytes + nonce + ciphertext


def _unwrap_data_key(
    wrapped_key: bytes,
    file_id: int,
    owner_id: int,
    encryption_version: str,
    keyring: dict[str, bytes],
    legacy_key_id: str
) -> bytes:
    expected_key_id = _key_id_for_version(
        encryption_version,
        keyring,
        legacy_key_id
    )

    if wrapped_key.startswith(WRAPPED_KEY_MAGIC):
        key_id_offset = len(WRAPPED_KEY_MAGIC)
        if len(wrapped_key) < key_id_offset + 1:
            raise FileEncryptionError("Invalid wrapped file key")
        key_id_size = wrapped_key[key_id_offset]
        key_id_end = key_id_offset + 1 + key_id_size
        if key_id_size < 1 or len(wrapped_key) != key_id_end + 12 + 48:
            raise FileEncryptionError("Invalid wrapped file key")
        try:
            key_id = wrapped_key[key_id_offset + 1:key_id_end].decode("ascii")
            _validate_key_id(key_id)
        except (UnicodeDecodeError, EncryptionConfigurationError) as exc:
            raise FileEncryptionError("Invalid wrapped file key") from exc
        if key_id != expected_key_id:
            raise FileEncryptionError("Wrapped key metadata does not match")
        nonce = wrapped_key[key_id_end:key_id_end + 12]
        ciphertext = wrapped_key[key_id_end + 12:]
        aad = _key_aad(file_id, owner_id, key_id)
        master_key = keyring[key_id]
    else:
        if encryption_version != ENCRYPTION_VERSION or len(wrapped_key) != 60:
            raise FileEncryptionError("Invalid wrapped file key")
        nonce = wrapped_key[:12]
        ciphertext = wrapped_key[12:]
        aad = _key_aad(file_id, owner_id)
        for master_key in keyring.values():
            try:
                return AESGCM(master_key).decrypt(nonce, ciphertext, aad)
            except InvalidTag:
                continue
        raise FileEncryptionError("File key could not be unwrapped")

    return AESGCM(master_key).decrypt(nonce, ciphertext, aad)


def encrypt_file(
    plaintext: bytes,
    file_id: int,
    owner_id: int
) -> tuple[bytes, bytes]:
    try:
        keyring, active_key_id, _ = _load_keyring()
        data_key = AESGCM.generate_key(bit_length=256)

        file_nonce = os.urandom(12)
        encrypted_contents = (
            file_nonce
            + AESGCM(data_key).encrypt(
                file_nonce,
                plaintext,
                _file_aad(file_id, owner_id)
            )
        )
        wrapped_key = _wrap_data_key(
            data_key,
            keyring[active_key_id],
            active_key_id,
            file_id,
            owner_id
        )
        return encrypted_contents, wrapped_key
    except EncryptionConfigurationError:
        raise
    except Exception as exc:
        raise FileEncryptionError("File encryption failed") from exc


def decrypt_file(
    encrypted_contents: bytes,
    wrapped_key: bytes,
    file_id: int,
    owner_id: int,
    encryption_version: str = ENCRYPTION_VERSION
) -> bytes:
    try:
        keyring, _, legacy_key_id = _load_keyring()
        data_key = _unwrap_data_key(
            wrapped_key,
            file_id,
            owner_id,
            encryption_version,
            keyring,
            legacy_key_id
        )

        if len(encrypted_contents) < 28:
            raise FileEncryptionError("Invalid encrypted file contents")
        file_nonce = encrypted_contents[:12]
        return AESGCM(data_key).decrypt(
            file_nonce,
            encrypted_contents[12:],
            _file_aad(file_id, owner_id)
        )
    except EncryptionConfigurationError:
        raise
    except (InvalidTag, ValueError) as exc:
        raise FileEncryptionError("File could not be decrypted") from exc
    except FileEncryptionError:
        raise
    except Exception as exc:
        raise FileEncryptionError("File could not be decrypted") from exc


def rewrap_file_key(
    wrapped_key: bytes,
    file_id: int,
    owner_id: int,
    encryption_version: str
) -> tuple[bytes, str]:
    try:
        keyring, active_key_id, legacy_key_id = _load_keyring()
        data_key = _unwrap_data_key(
            wrapped_key,
            file_id,
            owner_id,
            encryption_version,
            keyring,
            legacy_key_id
        )
        if (
            wrapped_key.startswith(WRAPPED_KEY_MAGIC)
            and encryption_version == f"{ENCRYPTION_VERSION}:{active_key_id}"
        ):
            return wrapped_key, encryption_version
        return (
            _wrap_data_key(
                data_key,
                keyring[active_key_id],
                active_key_id,
                file_id,
                owner_id
            ),
            f"{ENCRYPTION_VERSION}:{active_key_id}"
        )
    except EncryptionConfigurationError:
        raise
    except (InvalidTag, ValueError, FileEncryptionError) as exc:
        raise FileEncryptionError("File key could not be rotated") from exc
    except Exception as exc:
        raise FileEncryptionError("File key could not be rotated") from exc
