"""One-time local script to obtain a Google OAuth2 refresh token.

Usage:
    1. Go to Google Cloud Console > APIs & Services > Credentials
    2. Create an OAuth 2.0 Client ID (type: Web Application)
    3. Add http://localhost:8080/ as an authorized redirect URI
    4. Download the client secret JSON and place it in this directory as client_secret.json
    5. Run: python src/get_refresh_token.py
    6. Copy the printed refresh token into your Railway environment variables
"""

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/drive",
]

CLIENT_SECRET_FILE = Path(__file__).parent / "client_secret.json"


def main():
    if not CLIENT_SECRET_FILE.exists():
        print(f"Error: {CLIENT_SECRET_FILE} not found.")
        print("Download your OAuth client secret JSON from Google Cloud Console")
        print("and save it as src/client_secret.json")
        return

    flow = InstalledAppFlow.from_client_secrets_file(
        str(CLIENT_SECRET_FILE),
        scopes=SCOPES,
    )

    creds = flow.run_local_server(port=8080)

    print("\n--- OAuth2 Credentials ---")
    print(f"GOOGLE_REFRESH_TOKEN={creds.refresh_token}")

    # Also extract client_id and client_secret from the JSON for convenience
    with open(CLIENT_SECRET_FILE) as f:
        client_config = json.load(f)

    # Handle both "web" and "installed" credential types
    config = client_config.get("web") or client_config.get("installed", {})
    print(f"GOOGLE_CLIENT_ID={config.get('client_id', '(check your JSON)')}")
    print(f"GOOGLE_CLIENT_SECRET={config.get('client_secret', '(check your JSON)')}")
    print("\nSet these as environment variables in Railway.")


if __name__ == "__main__":
    main()
