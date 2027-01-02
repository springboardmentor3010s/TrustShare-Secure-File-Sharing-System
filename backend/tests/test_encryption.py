import base64
import json
import os
import unittest
from unittest.mock import patch

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from encryption import (
    ENCRYPTION_VERSION,
    current_encryption_version,
    decrypt_file,
    encrypt_file,
    rewrap_file_key
)


class EncryptionKeyTests(unittest.TestCase):
    def test_unversioned_wrapped_key_uses_historical_keyring_entry(self):
        file_id = 402
        owner_id = 73
        plaintext = b"legacy files can be rotated with retained historical keys"
        historical_key = os.urandom(32)
        current_legacy_key = os.urandom(32)
        active_key = os.urandom(32)
        data_key = AESGCM.generate_key(bit_length=256)

        file_nonce = os.urandom(12)
        file_aad = (
            f"trustshare:{ENCRYPTION_VERSION}:file:{owner_id}:{file_id}"
        ).encode("ascii")
        encrypted_file = file_nonce + AESGCM(data_key).encrypt(
            file_nonce,
            plaintext,
            file_aad
        )

        key_nonce = os.urandom(12)
        key_aad = (
            f"trustshare:{ENCRYPTION_VERSION}:key:{owner_id}:{file_id}"
        ).encode("ascii")
        legacy_wrapped_key = key_nonce + AESGCM(historical_key).encrypt(
            key_nonce,
            data_key,
            key_aad
        )

        with patch.dict(os.environ, {
            "FILE_ENCRYPTION_KEY": base64.urlsafe_b64encode(
                current_legacy_key
            ).decode("ascii"),
            "FILE_ENCRYPTION_KEYS": json.dumps({
                "legacy": base64.urlsafe_b64encode(
                    current_legacy_key
                ).decode("ascii"),
                "previous": base64.urlsafe_b64encode(
                    historical_key
                ).decode("ascii"),
                "active-2026": base64.urlsafe_b64encode(
                    active_key
                ).decode("ascii")
            }),
            "FILE_ENCRYPTION_ACTIVE_KEY_ID": "active-2026",
            "FILE_ENCRYPTION_LEGACY_KEY_ID": "legacy"
        }):
            self.assertEqual(
                decrypt_file(
                    encrypted_file,
                    legacy_wrapped_key,
                    file_id,
                    owner_id,
                    ENCRYPTION_VERSION
                ),
                plaintext
            )

            active_wrapped_key, active_version = rewrap_file_key(
                legacy_wrapped_key,
                file_id,
                owner_id,
                ENCRYPTION_VERSION
            )
            self.assertEqual(
                active_version,
                f"{ENCRYPTION_VERSION}:active-2026"
            )
            self.assertEqual(
                decrypt_file(
                    encrypted_file,
                    active_wrapped_key,
                    file_id,
                    owner_id,
                    active_version
                ),
                plaintext
            )

    def test_legacy_wrapped_key_decrypts_and_rewraps_to_active_key(self):
        file_id = 401
        owner_id = 72
        plaintext = b"key rotation leaves encrypted file bytes unchanged"
        legacy_key = os.urandom(32)
        active_key = os.urandom(32)
        data_key = AESGCM.generate_key(bit_length=256)

        file_nonce = os.urandom(12)
        file_aad = (
            f"trustshare:{ENCRYPTION_VERSION}:file:{owner_id}:{file_id}"
        ).encode("ascii")
        encrypted_file = file_nonce + AESGCM(data_key).encrypt(
            file_nonce,
            plaintext,
            file_aad
        )

        key_nonce = os.urandom(12)
        key_aad = (
            f"trustshare:{ENCRYPTION_VERSION}:key:{owner_id}:{file_id}"
        ).encode("ascii")
        legacy_wrapped_key = key_nonce + AESGCM(legacy_key).encrypt(
            key_nonce,
            data_key,
            key_aad
        )

        legacy_key_encoded = base64.urlsafe_b64encode(legacy_key).decode("ascii")
        active_key_encoded = base64.urlsafe_b64encode(active_key).decode("ascii")
        with patch.dict(os.environ, {
            "FILE_ENCRYPTION_KEY": legacy_key_encoded,
            "FILE_ENCRYPTION_KEYS": json.dumps({
                "legacy": legacy_key_encoded,
                "active-2026": active_key_encoded
            }),
            "FILE_ENCRYPTION_ACTIVE_KEY_ID": "active-2026",
            "FILE_ENCRYPTION_LEGACY_KEY_ID": "legacy"
        }):
            self.assertEqual(
                decrypt_file(
                    encrypted_file,
                    legacy_wrapped_key,
                    file_id,
                    owner_id,
                    ENCRYPTION_VERSION
                ),
                plaintext
            )

            active_wrapped_key, active_version = rewrap_file_key(
                legacy_wrapped_key,
                file_id,
                owner_id,
                ENCRYPTION_VERSION
            )
            self.assertEqual(active_version, current_encryption_version())
            self.assertEqual(
                decrypt_file(
                    encrypted_file,
                    active_wrapped_key,
                    file_id,
                    owner_id,
                    active_version
                ),
                plaintext
            )

            new_ciphertext, new_wrapped_key = encrypt_file(
                plaintext,
                file_id + 1,
                owner_id
            )
            self.assertEqual(
                decrypt_file(
                    new_ciphertext,
                    new_wrapped_key,
                    file_id + 1,
                    owner_id,
                    active_version
                ),
                plaintext
            )


if __name__ == "__main__":
    unittest.main()
