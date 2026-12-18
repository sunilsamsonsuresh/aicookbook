"""aicookbook.azure.secrets: read a secret from Azure Key Vault.

Needs the [data] extra:  pip install "aicookbook[data]"

Public function:
    get_secret(name)   returns the secret's value as text

Use it for secrets of other services (for example a partner's token).
Azure services themselves need no secrets: the SDK signs in with Entra ID.
This module never logs or prints a secret value. Errors show the name only.
Your identity needs the "Key Vault Secrets User" role on the vault.

Example:
    token = get_secret("partner-service-token")
"""

import re
import threading

from aicookbook.azure.identity import get_credential
from aicookbook.settings import _read_setting

# The Key Vault library comes with the [data] extra.
# If it is missing, "import aicookbook.azure.secrets" still works.
# get_secret() gives a clear error with the install command instead.
try:
    from azure.core.exceptions import ResourceNotFoundError
    from azure.keyvault.secrets import SecretClient
except ImportError:
    SecretClient = None


# ---- Part 1: fixed values ----

# Secret names: 1 to 127 letters, digits and "-".
SECRET_NAME_PATTERN = re.compile(r"^[A-Za-z0-9-]{1,127}$")

# One client for the vault, made once and reused. It keeps its own sign-in token.
_secret_client = None
_client_lock = threading.Lock()


# ---- Part 2: get_secret ----

def get_secret(name):
    """Return the current value of one secret in the vault (setting AZURE_KEYVAULT_URL)."""
    global _secret_client

    if SecretClient is None:
        raise ImportError('aicookbook.azure.secrets needs extra libraries. Install them with: pip install "aicookbook[data]"')
    if SECRET_NAME_PATTERN.match(name) is None:
        raise ValueError(f"Bad secret name: {name!r}. Use 1 to 127 letters, digits and \"-\".")

    with _client_lock:
        if _secret_client is None:
            _secret_client = SecretClient(vault_url=_read_setting("AZURE_KEYVAULT_URL"), credential=get_credential())

    try:
        secret = _secret_client.get_secret(name)
    except ResourceNotFoundError:
        # "from None" hides the library's error, so only our clear message shows.
        raise RuntimeError(f"No secret named {name!r} in the Key Vault.") from None

    return secret.value
