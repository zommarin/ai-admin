"""Gmail MCP server exposing Gmail tools for AI agents."""

import base64
import json
import logging
from dataclasses import asdict

from mcp.server.fastmcp import FastMCP

from .auth import get_credentials
from .gmail_client import GmailClient

logger = logging.getLogger(__name__)

mcp = FastMCP(
    "gmail",
    instructions=(
        "Gmail MCP server. Provides tools to search, read, and label emails, "
        "and to access attachments. Use gmail_search with Gmail query syntax "
        "(e.g. 'from:alice subject:report is:unread') to find messages."
    ),
)

_client: GmailClient | None = None


def _get_client() -> GmailClient:
    global _client
    if _client is None:
        creds = get_credentials()
        _client = GmailClient(creds)
    return _client


@mcp.tool()
def gmail_search(query: str = "", max_results: int = 10) -> str:
    """Search Gmail messages using Gmail query syntax.

    Args:
        query: Gmail search query (e.g. 'from:alice subject:report is:unread',
               'newer_than:2d', 'has:attachment', 'label:important').
               Empty string returns recent messages.
        max_results: Maximum number of messages to return (default 10, max 50).

    Returns:
        JSON array of message summaries with id, subject, sender,
        date, snippet, and labels.
    """
    max_results = min(max_results, 50)
    client = _get_client()
    messages = client.search_messages(query=query, max_results=max_results)
    return json.dumps([asdict(m) for m in messages], indent=2, ensure_ascii=False)


@mcp.tool()
def gmail_get_message(message_id: str) -> str:
    """Get the full content of an email message.

    Args:
        message_id: The Gmail message ID (obtained from gmail_search results).

    Returns:
        JSON object with full message details including body text, HTML, headers,
        labels, and attachment metadata.
    """
    client = _get_client()
    msg = client.get_message(message_id)
    result = asdict(msg)
    # Truncate very large HTML bodies to keep responses manageable
    if len(result.get("body_html", "")) > 50000:
        result["body_html"] = result["body_html"][:50000] + "\n... [truncated]"
    return json.dumps(result, indent=2, ensure_ascii=False)


@mcp.tool()
def gmail_get_attachment(message_id: str, attachment_id: str) -> str:
    """Download an email attachment and return it as base64-encoded data.

    Args:
        message_id: The Gmail message ID containing the attachment.
        attachment_id: The attachment ID (obtained from gmail_get_message results).

    Returns:
        JSON object with filename, size, and base64-encoded data.
    """
    client = _get_client()
    data, filename = client.get_attachment(message_id, attachment_id)
    return json.dumps({
        "filename": filename,
        "size": len(data),
        "data_base64": base64.b64encode(data).decode("ascii"),
    })


@mcp.tool()
def gmail_list_labels() -> str:
    """List all Gmail labels in the account.

    Returns:
        JSON array of labels with id, name, and type.
    """
    client = _get_client()
    labels = client.list_labels()
    return json.dumps(labels, indent=2, ensure_ascii=False)


@mcp.tool()
def gmail_add_labels(message_id: str, label_ids: list[str]) -> str:
    """Add labels to an email message.

    Args:
        message_id: The Gmail message ID.
        label_ids: List of label IDs to add (use gmail_list_labels to find IDs).

    Returns:
        Confirmation message.
    """
    client = _get_client()
    client.add_labels(message_id, label_ids)
    return json.dumps({"status": "ok", "message_id": message_id, "added": label_ids})


@mcp.tool()
def gmail_remove_labels(message_id: str, label_ids: list[str]) -> str:
    """Remove labels from an email message.

    Args:
        message_id: The Gmail message ID.
        label_ids: List of label IDs to remove.

    Returns:
        Confirmation message.
    """
    client = _get_client()
    client.remove_labels(message_id, label_ids)
    return json.dumps({"status": "ok", "message_id": message_id, "removed": label_ids})


@mcp.tool()
def gmail_create_label(name: str) -> str:
    """Create a new Gmail label.

    Args:
        name: The name for the new label (supports nesting with '/' separator,
              e.g. 'Projects/Active').

    Returns:
        JSON object with the created label details including its ID.
    """
    client = _get_client()
    label = client.create_label(name)
    return json.dumps(label, indent=2, ensure_ascii=False)
