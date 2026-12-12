"""Supplier contact mail tests use a Gmail MCP stand-in and never send a real email."""

import pytest
from fastapi.testclient import TestClient

from backend import mail
from backend.main import create_app
from tests.test_api import AUTH, make_settings
from tests.test_mail_mcp import ACCOUNT, search_text

SUPPLIER_ID = "SUP-0028"
SUPPLIER = "a.nowak.karton-nowak@suppliers.juliansibbing.de"
CONTACT = f"/api/contacts/{SUPPLIER_ID}"
EARLIER = "Sat, 12 Dec 2026 10:00:00 +0100"
LATER = "Sat, 12 Dec 2026 11:00:00 +0100"


def content(message_id, subject, sender, to, at, body):
    return (
        f"Message ID: {message_id}\nMessage-ID: <{message_id}@example.invalid>\n"
        f"Subject: {subject}\nFrom: {sender}\nTo: {to}\nCc: [not present in Gmail response]\nDate: {at}\n"
        f"\n--- BODY ---\n{body}"
    )


class GmailStub:
    def __init__(self):
        self.calls = []
        self.failure = None
        self.filed = {
            "sent": ("thread", "Carton delivery", ACCOUNT, SUPPLIER, EARLIER, "Can you confirm the dock ETA?"),
            "reply": ("thread", "Re: Carton delivery", SUPPLIER, ACCOUNT, LATER, "Confirmed for Monday."),
            "unrelated": ("other", "Private note", "different@example.invalid", ACCOUNT, LATER, "Not supplier mail."),
        }

    def __call__(self, tool, args):
        self.calls.append((tool, args))
        if tool == "search_gmail_messages":
            return False, search_text(
                *((message_id, thread, subject, sender, at)
                  for message_id, (thread, subject, sender, _to, at, _body) in self.filed.items())
            )
        if tool == "get_gmail_message_content":
            message_id = args["message_id"]
            _thread, subject, sender, to, at, body = self.filed[message_id]
            return False, content(message_id, subject, sender, to, at, body)
        if tool == "send_gmail_message":
            if self.failure:
                raise self.failure
            suffix = "" if len(self.sends) == 1 else f"-{len(self.sends)}"
            return False, f"Email sent! Message ID: sent-from-contacts{suffix}"
        raise AssertionError(f"Unexpected Gmail tool {tool}")

    @property
    def sends(self):
        return [args for tool, args in self.calls if tool == "send_gmail_message"]


@pytest.fixture
def connected(tmp_path, data_dir, monkeypatch):
    stub = GmailStub()
    monkeypatch.setattr(mail, "gmail", lambda: mail.GmailAdapter(account=ACCOUNT, caller=stub))
    app = create_app(make_settings(tmp_path, data_dir, mode="live"))
    return TestClient(app), stub


def test_directory_and_mail_are_scoped_to_the_selected_supplier(connected):
    client, gmail = connected
    directory = client.get("/api/contacts")
    assert directory.status_code == 200 and directory.json()["mailEnabled"]
    contacts = directory.json()["contacts"]
    assert len(contacts) == 6 and len({contact["email"] for contact in contacts}) == 6
    supplier = next(contact for contact in contacts if contact["id"] == SUPPLIER_ID)
    assert supplier["name"] == "Agnieszka Nowak" and supplier["email"] == SUPPLIER

    history = client.get(f"{CONTACT}/messages")
    assert history.status_code == 200 and history.json()["warning"] is None
    messages = history.json()["messages"]
    assert [message["id"] for message in messages] == ["reply", "sent"]
    assert [message["direction"] for message in messages] == ["received", "sent"]
    assert {message["threadId"] for message in messages} == {"thread"}
    assert messages[0]["body"] == "Confirmed for Monday."
    search = next(args for tool, args in gmail.calls if tool == "search_gmail_messages")
    assert f"from:{SUPPLIER}" in search["query"] and f"to:{SUPPLIER}" in search["query"]


def test_reply_uses_the_verified_thread_and_exact_recipient(connected):
    client, gmail = connected
    body = {"requestId": "threaded-reply", "subject": "Re: Carton delivery", "body": "Thanks for confirming.",
            "replyToMessageId": "reply"}
    sent = client.post(f"{CONTACT}/send", json=body, headers=AUTH)
    assert sent.status_code == 200 and sent.json()["status"] == "sent"
    assert gmail.sends[0]["to"] == SUPPLIER
    assert gmail.sends[0]["body"] == body["body"] and gmail.sends[0]["thread_id"] == "thread"

    denied = client.post(f"{CONTACT}/send", json={**body, "requestId": "wrong-thread", "replyToMessageId": "unrelated"}, headers=AUTH)
    assert 400 <= denied.status_code < 500
    changed_subject = client.post(f"{CONTACT}/send", json={**body, "requestId": "wrong-subject",
                                  "subject": "Different conversation"}, headers=AUTH)
    assert changed_subject.status_code == 422
    assert len(gmail.sends) == 1


def test_exact_send_retry_returns_the_delivery_and_records_it_for_history(connected):
    client, gmail = connected
    body = {"requestId": "unique-send", "subject": "Check delivery", "body": "Please confirm arrival."}
    first = client.post(f"{CONTACT}/send", json=body, headers=AUTH)
    again = client.post(f"{CONTACT}/send", json=body, headers=AUTH)
    changed = client.post(f"{CONTACT}/send", json={**body, "body": "Changed."}, headers=AUTH)
    assert first.status_code == 200 and first.json()["status"] == "sent"
    assert again.json() == first.json() and changed.status_code == 409
    assert len(gmail.sends) == 1
    assert any(message["id"] == "sent-from-contacts" for message in client.get(f"{CONTACT}/messages").json()["messages"])


def test_uncertain_delivery_keeps_the_reservation(connected):
    client, gmail = connected
    gmail.failure = mail.McpCallFailed("synthetic connection loss")
    body = {"requestId": "unknown-send", "subject": "Check delivery", "body": "Please confirm arrival."}
    first = client.post(f"{CONTACT}/send", json=body, headers=AUTH)
    again = client.post(f"{CONTACT}/send", json=body, headers=AUTH)
    assert first.status_code == 200 and first.json()["status"] == "delivery_unknown"
    assert again.json() == first.json() and len(gmail.sends) == 1


def test_directory_available_without_gmail_and_send_requires_live_browser_origin(tmp_path, data_dir, connected):
    client, gmail = connected
    body = {"requestId": "offline-send", "subject": "Subject", "body": "Message"}
    assert client.post(f"{CONTACT}/send", json=body).status_code == 403
    assert not gmail.sends

    replay = TestClient(create_app(make_settings(tmp_path, data_dir, db="replay.sqlite")))
    directory = replay.get("/api/contacts").json()
    assert len(directory["contacts"]) == 6 and not directory["mailEnabled"]
    assert 400 <= replay.post(f"{CONTACT}/send", json=body, headers=AUTH).status_code < 500
    assert not gmail.sends
