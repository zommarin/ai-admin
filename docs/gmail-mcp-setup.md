# Google Workspace MCP setup (Gmail + Drive + OpenCode)

Guide for setting up Google Workspace MCP servers (Gmail, Drive) with OpenCode.

## Architecture

Three MCP servers work together:

- **Google Gmail MCP** (`gmail_google_preview_*` tool prefix): label management, draft creation, thread reads, label CRUD. No attachment download, no direct send.
- **Google Drive MCP** (`drive_google_preview_*` tool prefix): file search, metadata, content read, copy, create, permissions.
- **GongRzhe Gmail MCP** (`gmail_*` tool prefix): kept for `download_attachment`, `batch_modify_emails`, `get_or_create_label`, `search_emails`, `read_email`, filter management. The `process-email` skill targets this MCP specifically.

## Tool gap: Google MCP vs GongRzhe

| Capability | GongRzhe (`gmail_*`) | Google (`gmail_google_preview_*`) |
| --- | --- | --- |
| Search messages | `search_emails` | `search_threads` (thread-shaped) |
| Read message body | `read_email` | `get_thread` (whole thread) |
| **Download attachment** | `download_attachment` | **NONE** — hard blocker for invoice flow |
| Batch label modification | `batch_modify_emails` | per-message `label_message` only |
| Get-or-create label | `get_or_create_label` | compose from `list_labels` + `create_label` |
| Send email directly | `send_email` | NONE — review-and-send via Gmail UI only |
| Filter CRUD | `create_filter`, `list_filters`, etc. | NONE |

## One-time GCP setup

### 1. Create a Cloud project

<https://console.cloud.google.com> -> new project under your workspace org. Note the **project number** (numeric) — needed for the Developer Preview application.

### 2. Enable APIs

```bash
gcloud services enable \
    gmail.googleapis.com \
    gmailmcp.googleapis.com \
    --project=YOUR_PROJECT_ID
```

Or one-click: `https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,gmailmcp.googleapis.com`

Gmail MCP API is separate from Gmail API. Both must be enabled.

For Drive, also enable:
```bash
gcloud services enable \
    drive.googleapis.com \
    drivemcp.googleapis.com \
    --project=YOUR_PROJECT_ID
```

### 3. OAuth consent screen (Google Auth Platform)

- **Branding:** App name (e.g. `Workspace MCP`), support email = your workspace email
- **Audience:** **Internal** (workspace-only — no Google verification needed)
- **Data Access -> Add or Remove Scopes -> Manually add scopes:**
  - `https://www.googleapis.com/auth/gmail.readonly`
  - `https://www.googleapis.com/auth/gmail.compose`
  - `https://www.googleapis.com/auth/gmail.modify` (for GongRzhe)
  - `https://www.googleapis.com/auth/gmail.settings.basic` (for GongRzhe)
  - `https://www.googleapis.com/auth/drive.readonly`
  - `https://www.googleapis.com/auth/drive.file`

### 4. OAuth client

- Google Auth Platform -> **Clients -> Create Client**
- Type: **Desktop app**
- Name: e.g. `opencode-workspace-mcp`
- Copy **Client ID** and **Client Secret**

### 5. Apply to Workspace Developer Preview Program

**Required** — without this the API returns 403 on every tool call.

1. Read the [Program Terms](https://developers.google.com/workspace/preview#dpp-terms)
2. Submit the [application form](https://docs.google.com/forms/d/e/1FAIpQLSd7BiMXXHDlUDkF7G0TSY5zfJbQwFNH3m6K_ZYFi7vCHLFbng/viewform?resourcekey=0-1uHeVg8junj3PPTLNcn7WQ)
   - Workspace email
   - **GCP project number** (not the project ID — the numeric number)
   - Use case description
3. Wait for the approval email (couple of days). Covers ALL preview MCP servers (Gmail, Drive, Calendar, Chat, People).

### 6. (Optional) Workspace admin policy

Only needed if `access_blocked` / `admin_policy_enforced` appears:

- Admin console -> Security -> Access and data control -> API controls -> Manage Third-Party App Access -> Add app -> OAuth Client ID -> paste client ID -> Access type: **Trusted**

## Local setup

### 1. Env vars

Put the OAuth client creds somewhere your shell loads (`~/.zshrc`, direnv `.envrc.local`, etc.):

```bash
export GOOGLE_MCP_CLIENT_ID="...apps.googleusercontent.com"
export GOOGLE_MCP_CLIENT_SECRET="GOCSPX-..."
```

### 2. GongRzhe setup (for attachment downloads)

Drop the OAuth client into `~/.gmail-mcp/`:

```bash
mkdir -p ~/.gmail-mcp
python3 -c "
import json, os, pathlib
keys = {
    'installed': {
        'client_id': os.environ['GOOGLE_MCP_CLIENT_ID'],
        'client_secret': os.environ['GOOGLE_MCP_CLIENT_SECRET'],
        'auth_uri': 'https://accounts.google.com/o/oauth2/auth',
        'token_uri': 'https://oauth2.googleapis.com/token',
        'auth_provider_x509_cert_url': 'https://www.googleapis.com/oauth2/v1/certs',
        'redirect_uris': ['http://localhost:3000/oauth2callback']
    }
}
p = pathlib.Path.home() / '.gmail-mcp' / 'gcp-oauth.keys.json'
p.write_text(json.dumps(keys, indent=2))
p.chmod(0o600)
print(f'Wrote {p}')
"
```

Then run the one-time OAuth dance:

```bash
npx -y @gongrzhe/server-gmail-autoauth-mcp auth
```

This opens a browser, you consent, tokens land in `~/.gmail-mcp/credentials.json`.

### 3. Google official MCP OAuth dance

OpenCode's OAuth auto-trigger doesn't fire for Google's MCP servers (they return 200 on `initialize`, only 401 on tool calls). Run this Python script manually per product:

```python
#!/usr/bin/env python3
"""Manually do Google OAuth and inject tokens into opencode's mcp-auth.json."""
from __future__ import annotations
import base64, hashlib, http.server, json, os, secrets, sys, time
import urllib.parse, urllib.request, webbrowser
from pathlib import Path

# --- EDIT THESE THREE PER PRODUCT ---
SCOPES = (
    "https://www.googleapis.com/auth/gmail.readonly "
    "https://www.googleapis.com/auth/gmail.compose"
)
SERVER_URL = "https://gmailmcp.googleapis.com/mcp/v1"
BUCKET = "gmail_google_preview"  # must match key in opencode.json
# --- END EDIT ---

CLIENT_ID = os.environ.get("GOOGLE_MCP_CLIENT_ID")
CLIENT_SECRET = os.environ.get("GOOGLE_MCP_CLIENT_SECRET")
REDIRECT_PORT = 8765
REDIRECT_URI = f"http://localhost:{REDIRECT_PORT}/callback"
MCP_AUTH = Path.home() / ".local/share/opencode/mcp-auth.json"

if not CLIENT_ID or not CLIENT_SECRET:
    sys.exit("Set GOOGLE_MCP_CLIENT_ID and GOOGLE_MCP_CLIENT_SECRET first.")

def b64url(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).decode().rstrip("=")

code_verifier = b64url(secrets.token_bytes(32))
code_challenge = b64url(hashlib.sha256(code_verifier.encode()).digest())
state = secrets.token_urlsafe(16)

auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
    "client_id": CLIENT_ID, "redirect_uri": REDIRECT_URI,
    "response_type": "code", "scope": SCOPES,
    "code_challenge": code_challenge, "code_challenge_method": "S256",
    "state": state, "access_type": "offline", "prompt": "consent",
})

print(f"\nOpening browser. If it doesn't open, visit:\n  {auth_url}\n")

received: dict = {"code": None, "state": None, "error": None}

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        received["code"] = q.get("code", [None])[0]
        received["state"] = q.get("state", [None])[0]
        received["error"] = q.get("error", [None])[0]
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        msg = f"<h1>Error: {received['error']}</h1>" if received["error"] else "<h1>OK - close this tab.</h1>"
        self.wfile.write(msg.encode())
    def log_message(self, *_a, **_k): pass

srv = http.server.HTTPServer(("localhost", REDIRECT_PORT), Handler)
webbrowser.open(auth_url)
print(f"Waiting for callback on {REDIRECT_URI} ...")
srv.handle_request()
srv.server_close()

if received["error"]: sys.exit(f"OAuth error: {received['error']}")
if received["state"] != state: sys.exit("State mismatch.")
if not received["code"]: sys.exit("No code received.")

print("Exchanging code for tokens ...")
req = urllib.request.Request("https://oauth2.googleapis.com/token",
    data=urllib.parse.urlencode({
        "client_id": CLIENT_ID, "client_secret": CLIENT_SECRET,
        "code": received["code"], "code_verifier": code_verifier,
        "grant_type": "authorization_code", "redirect_uri": REDIRECT_URI,
    }).encode(), method="POST")
try:
    tokens = json.loads(urllib.request.urlopen(req).read())
except urllib.error.HTTPError as e:
    sys.exit(f"Token exchange failed ({e.code}): {e.read().decode()}")

print(f"Got tokens. scope={tokens.get('scope')}")

now = time.time()
existing = {}
if MCP_AUTH.exists():
    try: existing = json.loads(MCP_AUTH.read_text())
    except json.JSONDecodeError: pass

existing[BUCKET] = {
    "tokens": {
        "accessToken": tokens["access_token"],
        "refreshToken": tokens.get("refresh_token", ""),
        "expiresAt": now + tokens.get("expires_in", 3600),
        "scope": tokens.get("scope", SCOPES),
    },
    "clientInfo": {"clientId": CLIENT_ID, "clientIdIssuedAt": int(now)},
    "serverUrl": SERVER_URL,
}

MCP_AUTH.parent.mkdir(parents=True, exist_ok=True)
MCP_AUTH.write_text(json.dumps(existing, indent=2))
os.chmod(MCP_AUTH, 0o600)
print(f"\nWrote tokens to {MCP_AUTH}")
print("Restart opencode to pick up the new tokens.")
```

Run it twice — once for Gmail (defaults above), once for Drive:
- Change `SCOPES` to `drive.readonly drive.file`
- Change `SERVER_URL` to `https://drivemcp.googleapis.com/mcp/v1`
- Change `BUCKET` to `drive_google_preview`

### Product settings reference

| Product | SCOPES | SERVER_URL | BUCKET |
| --- | --- | --- | --- |
| Gmail | `gmail.readonly gmail.compose` | `https://gmailmcp.googleapis.com/mcp/v1` | `gmail_google_preview` |
| Drive | `drive.readonly drive.file` | `https://drivemcp.googleapis.com/mcp/v1` | `drive_google_preview` |
| Calendar | `calendar.calendarlist.readonly calendar.events.freebusy calendar.events.readonly` | `https://calendarmcp.googleapis.com/mcp/v1` | `calendar_google_preview` |

### 4. Verify

```bash
# GongRzhe tokens
jq '{scope, expiry: .expiry_date}' ~/.gmail-mcp/credentials.json

# Google MCP tokens
jq '.gmail_google_preview.tokens | {scope, expiresAt}' ~/.local/share/opencode/mcp-auth.json

# Smoke test
TOKEN=$(jq -r '.gmail_google_preview.tokens.accessToken' ~/.local/share/opencode/mcp-auth.json)
curl -sH "Authorization: Bearer $TOKEN" \
    https://gmail.googleapis.com/gmail/v1/users/me/labels | jq '.labels[0]'
```

In opencode: restart session, `/mcp list` should show servers connected.

## Pitfall: `mcp-auth.json` bucket keys

OpenCode stores per-MCP OAuth state under the same key as the MCP entry name in `opencode.json`. If you rename an entry, move tokens to match:

```bash
python3 -c "
import json, pathlib
p = pathlib.Path.home() / '.local/share/opencode/mcp-auth.json'
data = json.loads(p.read_text())
src = data.pop('OLD_KEY')
data['NEW_KEY'] = {'tokens': src['tokens'], 'clientInfo': src['clientInfo'], 'serverUrl': src['serverUrl']}
p.write_text(json.dumps(data, indent=2))
"
```

## References

- [Configure the Google Workspace MCP servers](https://developers.google.com/workspace/guides/configure-mcp-servers)
- [Google Workspace Developer Preview Program](https://developers.google.com/workspace/preview)
- [Developer Preview application form](https://docs.google.com/forms/d/e/1FAIpQLSd7BiMXXHDlUDkF7G0TSY5zfJbQwFNH3m6K_ZYFi7vCHLFbng/viewform?resourcekey=0-1uHeVg8junj3PPTLNcn7WQ)
- [OpenCode MCP docs](https://opencode.ai/docs/mcp-servers)
