"""aicookbook.azure.identity: one shared Azure sign-in for the whole app.

Public function:
    get_credential()   the one shared DefaultAzureCredential

Every aicookbook function that calls Azure gets its sign-in from get_credential().
The credential is made once, on the first call, and then shared.
(The earlier SDK, aikit, made a new one for each client: 11 sign-ins per request.)

How DefaultAzureCredential finds who you are:
    - On a laptop: your Azure CLI sign-in (run "az login" first).
    - In Azure: the managed identity of the app.
    - Optional: set AZURE_TOKEN_CREDENTIALS to use only one way, for example
      AZURE_TOKEN_CREDENTIALS=ManagedIdentityCredential in Azure.

There are no API keys and no passwords in aicookbook.

Example:
    from aicookbook.azure.identity import get_credential

    credential = get_credential()
"""

import threading

from azure.identity import DefaultAzureCredential


# ---- Part 1: where the shared credential is kept ----
# None means "not made yet". get_credential() makes it on the first call.
_shared_credential = None

# A lock lets only one thread at a time make the credential.
# Without it, two threads that start at the same moment could each make one.
_credential_lock = threading.Lock()


# ---- Part 2: the public function ----

def get_credential():
    """Return the one shared Azure credential for the whole app. Make it on the first call.

    Making the credential does not sign in yet. The first Azure call signs in,
    and the credential keeps the token until it expires.

    Example:
        credential = get_credential()
    """
    global _shared_credential

    # Only one thread at a time can run the lines inside "with".
    with _credential_lock:
        # Make the credential only if no one made it before.
        if _shared_credential is None:
            _shared_credential = DefaultAzureCredential()

    return _shared_credential
