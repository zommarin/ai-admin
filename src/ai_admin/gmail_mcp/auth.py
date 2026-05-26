"""Gmail OAuth2 authentication helpers."""

import logging
from pathlib import Path

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

logger = logging.getLogger(__name__)

GOOGLE_ACCOUNT = "anders@zommarin.se"

SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.labels",
    "https://www.googleapis.com/auth/gmail.modify",
]

DEFAULT_CREDENTIALS_PATH = Path("~/.config/gmail-mcp/credentials.json").expanduser()
DEFAULT_TOKEN_PATH = Path("~/.config/gmail-mcp/token.json").expanduser()


def get_credentials(
    credentials_path: Path = DEFAULT_CREDENTIALS_PATH,
    token_path: Path = DEFAULT_TOKEN_PATH,
) -> Credentials:
    """Load or create OAuth2 credentials for Gmail API access.

    On first run, opens a browser for the OAuth consent flow and saves
    the resulting token. On subsequent runs, loads the saved token and
    refreshes it if expired.
    """
    creds: Credentials | None = None

    if token_path.exists():
        creds = Credentials.from_authorized_user_file(
            str(token_path), SCOPES
        )

    if creds and creds.valid:
        return creds

    if creds and creds.expired and creds.refresh_token:
        logger.info("Refreshing expired token")
        creds.refresh(Request())
    else:
        if not credentials_path.exists():
            raise FileNotFoundError(
                f"OAuth credentials file not found at {credentials_path}. "
                "Download it from Google Cloud Console "
                "> APIs & Services > Credentials."
            )
        flow = InstalledAppFlow.from_client_secrets_file(
            str(credentials_path),
            SCOPES,
            redirect_uri="urn:ietf:wg:oauth:2.0:oob",
        )
        auth_url, _ = flow.authorization_url(
            prompt="consent",
            login_hint=GOOGLE_ACCOUNT,
        )
        print(f"\nOpen this URL in your browser:\n\n{auth_url}\n")
        code = input("Enter the authorization code: ").strip()
        flow.fetch_token(code=code)
        creds = flow.credentials  # type: ignore[assignment]

    assert creds is not None
    token_path.parent.mkdir(parents=True, exist_ok=True)
    token_path.write_text(creds.to_json())
    logger.info("Token saved to %s", token_path)

    return creds
