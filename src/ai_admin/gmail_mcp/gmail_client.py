"""Thin wrapper around the Gmail API."""

import base64
import email.message
import email.policy
from dataclasses import dataclass

from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build


@dataclass
class Attachment:
    filename: str
    mime_type: str
    size: int
    attachment_id: str
    message_id: str


@dataclass
class MessageSummary:
    id: str
    thread_id: str
    subject: str
    sender: str
    to: str
    date: str
    snippet: str
    label_ids: list[str]


@dataclass
class MessageDetail:
    id: str
    thread_id: str
    subject: str
    sender: str
    to: str
    cc: str
    date: str
    body_text: str
    body_html: str
    label_ids: list[str]
    attachments: list[Attachment]


class GmailClient:
    def __init__(self, credentials: Credentials) -> None:
        self.service = build("gmail", "v1", credentials=credentials)
        self.users = self.service.users()

    def search_messages(
        self, query: str = "", max_results: int = 10
    ) -> list[MessageSummary]:
        resp = (
            self.users()
            .messages()
            .list(userId="me", q=query, maxResults=max_results)
            .execute()
        )
        messages = resp.get("messages", [])
        results = []
        for msg_ref in messages:
            msg = (
                self.users()
                .messages()
                .get(userId="me", id=msg_ref["id"], format="metadata",
                     metadataHeaders=["Subject", "From", "To", "Date"])
                .execute()
            )
            results.append(self._parse_summary(msg))
        return results

    def get_message(self, message_id: str) -> MessageDetail:
        msg = (
            self.users()
            .messages()
            .get(userId="me", id=message_id, format="raw")
            .execute()
        )
        raw = base64.urlsafe_b64decode(msg["raw"])
        parsed = email.message_from_bytes(raw, policy=email.policy.default)

        body_text = ""
        body_html = ""
        attachments: list[Attachment] = []

        if parsed.is_multipart():
            for part in parsed.walk():
                content_type = part.get_content_type()
                disposition = str(part.get("Content-Disposition", ""))
                if "attachment" in disposition:
                    attachments.append(
                        self._attachment_info(part, message_id)
                    )
                elif content_type == "text/plain" and not body_text:
                    body_text = part.get_content()
                elif content_type == "text/html" and not body_html:
                    body_html = part.get_content()
        else:
            content_type = parsed.get_content_type()
            if content_type == "text/plain":
                body_text = parsed.get_content()
            elif content_type == "text/html":
                body_html = parsed.get_content()

        # Also get attachment metadata from the API (for attachment IDs)
        if not attachments:
            attachments = self._get_attachment_metadata(message_id)

        return MessageDetail(
            id=msg["id"],
            thread_id=msg["threadId"],
            subject=str(parsed.get("Subject", "")),
            sender=str(parsed.get("From", "")),
            to=str(parsed.get("To", "")),
            cc=str(parsed.get("Cc", "")),
            date=str(parsed.get("Date", "")),
            body_text=body_text,
            body_html=body_html,
            label_ids=msg.get("labelIds", []),
            attachments=attachments,
        )

    def get_attachment(self, message_id: str, attachment_id: str) -> tuple[bytes, str]:
        """Return (data_bytes, filename) for an attachment."""
        # Get attachment data
        att = (
            self.users()
            .messages()
            .attachments()
            .get(userId="me", messageId=message_id, id=attachment_id)
            .execute()
        )
        data = base64.urlsafe_b64decode(att["data"])

        # Get filename from message metadata
        msg = (
            self.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )
        filename = self._find_attachment_filename(msg["payload"], attachment_id)
        return data, filename or "attachment"

    def list_labels(self) -> list[dict]:
        resp = self.users().labels().list(userId="me").execute()
        return resp.get("labels", [])

    def add_labels(self, message_id: str, label_ids: list[str]) -> None:
        self.users().messages().modify(
            userId="me",
            id=message_id,
            body={"addLabelIds": label_ids},
        ).execute()

    def remove_labels(self, message_id: str, label_ids: list[str]) -> None:
        self.users().messages().modify(
            userId="me",
            id=message_id,
            body={"removeLabelIds": label_ids},
        ).execute()

    def create_label(self, name: str) -> dict:
        label = {
            "name": name,
            "labelListVisibility": "labelShow",
            "messageListVisibility": "show",
        }
        return self.users().labels().create(userId="me", body=label).execute()

    def _parse_summary(self, msg: dict) -> MessageSummary:
        headers = {h["name"]: h["value"] for h in msg["payload"]["headers"]}
        return MessageSummary(
            id=msg["id"],
            thread_id=msg["threadId"],
            subject=headers.get("Subject", ""),
            sender=headers.get("From", ""),
            to=headers.get("To", ""),
            date=headers.get("Date", ""),
            snippet=msg.get("snippet", ""),
            label_ids=msg.get("labelIds", []),
        )

    def _attachment_info(
        self, part: email.message.EmailMessage, message_id: str
    ) -> Attachment:
        filename = part.get_filename() or "unnamed"
        return Attachment(
            filename=filename,
            mime_type=part.get_content_type(),
            size=len(part.get_content()),
            attachment_id="",  # Will be resolved via API if needed
            message_id=message_id,
        )

    def _get_attachment_metadata(self, message_id: str) -> list[Attachment]:
        """Get attachment metadata using the API (gives us attachment IDs)."""
        msg = (
            self.users()
            .messages()
            .get(userId="me", id=message_id, format="full")
            .execute()
        )
        attachments = []
        self._walk_parts(msg["payload"], message_id, attachments)
        return attachments

    def _walk_parts(
        self, payload: dict, message_id: str, attachments: list[Attachment]
    ) -> None:
        if "parts" in payload:
            for part in payload["parts"]:
                self._walk_parts(part, message_id, attachments)
        body = payload.get("body", {})
        if body.get("attachmentId"):
            attachments.append(
                Attachment(
                    filename=payload.get("filename", "unnamed"),
                    mime_type=payload.get("mimeType", "application/octet-stream"),
                    size=body.get("size", 0),
                    attachment_id=body["attachmentId"],
                    message_id=message_id,
                )
            )

    def _find_attachment_filename(
        self, payload: dict, attachment_id: str
    ) -> str | None:
        if payload.get("body", {}).get("attachmentId") == attachment_id:
            return payload.get("filename")
        for part in payload.get("parts", []):
            result = self._find_attachment_filename(part, attachment_id)
            if result:
                return result
        return None
