"""Gmail through the MCP server: adapter refusals, outcomes and parsing, and the Reply Reader.

Offline. The adapter gets a fake tool caller that returns workspace-mcp 2.10.1 style text, and the
conftest fixture makes any call to a real MCP server fail the test, so no test can send an email.
"""
from __future__ import annotations

import asyncio
import sys

import pytest
from fastapi.testclient import TestClient

from backend import mail
from backend.db import connect
from backend.main import create_app
from tests.conftest import CARTON_ID
from tests.test_api import AUTH, make_settings, new_draft

ACCOUNT = "agent@example.invalid"


class FakeCaller:
    """Records tool calls and answers from a script of (is_error, text) or exceptions per tool name."""

    def __init__(self, **answers):
        self.answers = {name: list(v) if isinstance(v, list) else [v] for name, v in answers.items()}
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, name, arguments):
        self.calls.append((name, arguments))
        queue = self.answers.get(name) or [(True, f"no scripted answer for {name}")]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def count(self, name):
        return sum(1 for n, _ in self.calls if n == name)


def search_text(*rows):
    """Search output in the shape workspace-mcp prints (headers included)."""
    lines = [f"Found {len(rows)} messages matching 'q':", ""]
    for i, (mid, tid, subject, sender, date) in enumerate(rows, 1):
        lines += [f"  {i}. Message ID: {mid}", f"     Subject: {subject}", f"     From: {sender}",
                  f"     Date: {date}", f"     Web Link: https://mail.google.com/mail/u/0/#all/{mid}",
                  f"     Thread ID: {tid}", f"     Thread Link: https://mail.google.com/mail/u/0/#all/{tid}", ""]
    return "\n".join(lines)


def message_text(mid, subject, sender, date, body):
    return "\n".join([f"Message ID: {mid}", f"Subject: {subject}", f"From: {sender}", f"Date: {date}",
                      "To: agent@example.invalid", "Cc: [not present in Gmail response]", f"\n--- BODY ---\n{body}"])


SIGN_IN = ("**ACTION REQUIRED: Google Authentication Needed for agent@example.invalid**\n\n"
           "   Authorization URL: https://accounts.google.com/o/oauth2/auth?client_id=x&state=y\n")


def adapter(caller):
    return mail.GmailAdapter(account=ACCOUNT, caller=caller)


# ---------------------------------------------------------------- send: refusals before any request

def test_without_a_registered_mailbox_nothing_is_called():
    caller = FakeCaller()
    with pytest.raises(mail.MailNotConfigured):
        mail.GmailAdapter(account=None, caller=caller).send(to="a@b.invalid", subject="s", body="b")
    assert caller.calls == []


def test_from_env_without_gmail_account_refuses():
    with pytest.raises(mail.MailNotConfigured):
        mail.GmailAdapter.from_env().send(to="a@b.invalid", subject="s", body="b")


@pytest.mark.parametrize("to,subject", [("a@b.invalid", "two\nlines"), ("a@b.invalid\r\nBcc: x@y.invalid", "s"),
                                        ("a@b.invalid, c@d.invalid", "s"), ("not an address", "s")])
def test_a_message_that_cannot_be_built_is_refused_before_the_request(to, subject):
    caller = FakeCaller()
    with pytest.raises(mail.MailNotConfigured):
        adapter(caller).send(to=to, subject=subject, body="b")
    assert caller.calls == []


def test_an_unreachable_mcp_server_is_a_refusal_not_an_unknown_outcome():
    caller = FakeCaller(send_gmail_message=mail.McpUnavailable("cannot reach"))
    with pytest.raises(mail.MailNotConfigured):
        adapter(caller).send(to="a@b.invalid", subject="s", body="b")


def test_a_sign_in_request_is_a_refusal_and_carries_the_link():
    caller = FakeCaller(send_gmail_message=(True, SIGN_IN))
    with pytest.raises(mail.MailNotConfigured) as err:
        adapter(caller).send(to="a@b.invalid", subject="s", body="b")
    assert "https://accounts.google.com/o/oauth2/auth" in str(err.value)


# ---------------------------------------------------------------- send: outcomes after the request

def test_success_returns_the_message_id_and_looks_up_the_thread():
    caller = FakeCaller(
        send_gmail_message=(False, "Email sent! Message ID: m-1"),
        search_gmail_messages=(False, search_text(("m-1", "t-1", "[Chase C-001] Dock", ACCOUNT, "Sat, 12 Dec 2026 10:00:00 +0100"))),
    )
    result = adapter(caller).send(to="Agnieszka <a@b.invalid>", subject="[Chase C-001] Dock", body="hello")
    assert (result.message_id, result.thread_id) == ("m-1", "t-1")
    name, args = caller.calls[0]
    assert name == "send_gmail_message" and caller.count("send_gmail_message") == 1
    assert args == {"user_google_email": ACCOUNT, "to": "Agnieszka <a@b.invalid>", "subject": "[Chase C-001] Dock",
                    "body": "hello", "body_format": "plain"}


def test_a_failed_thread_lookup_never_changes_a_successful_send():
    caller = FakeCaller(send_gmail_message=(False, "Email sent! Message ID: m-2"),
                        search_gmail_messages=RuntimeError("search broke"))
    result = adapter(caller).send(to="a@b.invalid", subject="s", body="b")
    assert (result.message_id, result.thread_id) == ("m-2", "")


def test_connection_loss_after_the_request_is_unknown_and_not_retried():
    caller = FakeCaller(send_gmail_message=mail.McpCallFailed("no result"))
    with pytest.raises(mail.DispatchUnknown):
        adapter(caller).send(to="a@b.invalid", subject="s", body="b")
    assert caller.count("send_gmail_message") == 1  # one provider attempt per approved draft


def test_a_tool_error_after_the_request_is_unknown():
    caller = FakeCaller(send_gmail_message=(True, "Gmail API error: quota exceeded"))
    with pytest.raises(mail.DispatchUnknown):
        adapter(caller).send(to="a@b.invalid", subject="s", body="b")


def test_success_text_without_a_message_id_is_unknown():
    caller = FakeCaller(send_gmail_message=(False, "Email sent!"))
    with pytest.raises(mail.DispatchUnknown):
        adapter(caller).send(to="a@b.invalid", subject="s", body="b")


# ---------------------------------------------------------------- reconcile lookup

def test_find_sent_needs_exactly_one_match_with_the_same_subject():
    one = search_text(("m-5", "t-5", "[Chase C-002] Dock", ACCOUNT, "Sat, 12 Dec 2026 10:00:00 +0100"))
    two = search_text(("m-5", "t-5", "[Chase C-002] Dock", ACCOUNT, "x"), ("m-6", "t-6", "[Chase C-002] Dock", ACCOUNT, "x"))
    other = search_text(("m-7", "t-7", "Re: [Chase C-002] Dock", ACCOUNT, "x"))
    args = dict(chase_reference="[Chase C-002]", recipient="a@b.invalid", subject="[Chase C-002] Dock")
    assert adapter(FakeCaller(search_gmail_messages=(False, one))).find_sent(**args).message_id == "m-5"
    assert adapter(FakeCaller(search_gmail_messages=(False, two))).find_sent(**args) is None
    assert adapter(FakeCaller(search_gmail_messages=(False, other))).find_sent(**args) is None
    assert adapter(FakeCaller(search_gmail_messages=(False, "No messages found for query: 'q'"))).find_sent(**args) is None


def test_find_sent_without_sign_in_is_not_configured():
    with pytest.raises(mail.MailNotConfigured):
        adapter(FakeCaller(search_gmail_messages=(True, SIGN_IN))).find_sent(
            chase_reference="[Chase C-1]", recipient="a@b.invalid", subject="s")


# ---------------------------------------------------------------- reply reading

def test_list_replies_reads_headers_strips_quotes_and_uses_berlin_time():
    body = "Hi, 6,000 cartons arrive Friday 05:30, 14,000 on Monday.\n\nOn Fri, 11 Dec 2026 Agent wrote:\n> can you confirm"
    caller = FakeCaller(
        search_gmail_messages=(False, search_text(("r-1", "t-1", "Re: [Chase C-003] Dock", "a@b.invalid", "x"))),
        get_gmail_message_content=(False, message_text("r-1", "Re: [Chase C-003] Dock", "Agnieszka Nowak <A@B.invalid>",
                                                       "Sat, 12 Dec 2026 08:15:00 +0000", body)),
    )
    (reply,) = adapter(caller).list_replies(chase_reference="[Chase C-003]", sender="a@b.invalid", since="2026-12-12T09:00:00+01:00")
    assert reply.message_id == "r-1" and reply.thread_id == "t-1"
    assert reply.sender == "a@b.invalid"
    assert reply.received_at == "2026-12-12T09:15:00"
    assert reply.body == "Hi, 6,000 cartons arrive Friday 05:30, 14,000 on Monday."
    query = caller.calls[0][1]["query"]
    assert 'from:a@b.invalid' in query and 'subject:"[Chase C-003]"' in query and "-in:sent" in query and "after:" in query
    assert caller.calls[0][1]["page_size"] == 20


def test_list_replies_does_not_download_messages_already_on_file():
    caller = FakeCaller(
        search_gmail_messages=(False, search_text(("r-1", "t-1", "Re: [Chase C-005]", "a@b.invalid", "x"),
                                                  ("r-2", "t-1", "Re: [Chase C-005]", "a@b.invalid", "x"))),
        get_gmail_message_content=(False, message_text("r-2", "Re: [Chase C-005]", "a@b.invalid",
                                                       "Sat, 12 Dec 2026 08:15:00 +0000", "Monday works.")),
    )
    replies = adapter(caller).list_replies(chase_reference="[Chase C-005]", sender="a@b.invalid",
                                           since="2026-12-12T09:00:00", skip_ids={"r-1"})
    assert [r.message_id for r in replies] == ["r-2"]
    assert [a["message_id"] for n, a in caller.calls if n == "get_gmail_message_content"] == ["r-2"]


def test_a_reply_without_a_text_body_has_an_empty_body():
    caller = FakeCaller(
        search_gmail_messages=(False, search_text(("r-2", "t-2", "Re: [Chase C-004]", "a@b.invalid", "x"))),
        get_gmail_message_content=(False, message_text("r-2", "Re: [Chase C-004]", "a@b.invalid",
                                                       "Sat, 12 Dec 2026 08:15:00 +0000", "[No text/plain body found]")),
    )
    (reply,) = adapter(caller).list_replies(chase_reference="[Chase C-004]", sender="a@b.invalid", since="2026-12-12T09:00:00")
    assert reply.body == ""


def test_the_real_caller_reports_an_unreachable_server_as_unavailable():
    pytest.importorskip("mcp")
    # Port 9 (discard) is closed on a normal machine: the session cannot open, so nothing is sent.
    with pytest.raises(mail.McpUnavailable) as err:
        asyncio.run(mail.McpToolCaller("http://127.0.0.1:9/mcp", timeout_s=5)._call("search_gmail_messages", {}))
    message = str(err.value)
    assert "ExceptionGroup" not in message and "python -m backend.mail serve" in message


def _real_transport_caller(url="http://127.0.0.1:9/mcp"):
    """The real MCP caller, reached through _call (the conftest guard only blocks __call__)."""
    return lambda name, args: asyncio.run(mail.McpToolCaller(url, timeout_s=5)._call(name, args))


def test_a_missing_mcp_package_is_a_refusal_not_an_unknown_outcome(monkeypatch):
    monkeypatch.setitem(sys.modules, "mcp", None)  # the same effect as the package not being installed
    with pytest.raises(mail.McpUnavailable) as err:
        asyncio.run(mail.McpToolCaller("http://127.0.0.1:9/mcp")._call("send_gmail_message", {}))
    assert "pip install -r requirements.txt" in str(err.value)
    with pytest.raises(mail.MailNotConfigured):
        adapter(_real_transport_caller()).send(to="a@b.invalid", subject="s", body="b")
    with pytest.raises(mail.MailNotConfigured):
        adapter(_real_transport_caller()).list_replies(chase_reference="[Chase C-9]", sender="a@b.invalid", since="2026-12-12T09:00:00")


def test_a_send_without_the_mcp_package_is_recorded_as_failed(tmp_path, data_dir, monkeypatch):
    monkeypatch.setitem(sys.modules, "mcp", None)
    monkeypatch.setenv("GMAIL_ACCOUNT_ID", ACCOUNT)
    monkeypatch.setattr(mail, "gmail", lambda: adapter(_real_transport_caller()))
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db="no-mcp.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    assert sent["status"] == "failed"
    assert "pip install -r requirements.txt" in sent["failureReason"]
    assert sent["providerMessageId"] is None


# ---------------------------------------------------------------- Reply Reader through the API

class FakeGmail:
    def __init__(self, mailbox=ACCOUNT, replies=None, error=None):
        self.mailbox = mailbox
        self.replies = replies or []
        self.error = error
        self.sent: list[dict] = []
        self.reads = 0

    def send(self, *, to, subject, body):
        self.sent.append({"to": to, "subject": subject})
        return mail.SendResult(message_id="m-100", thread_id="t-100")

    def list_replies(self, **kwargs):
        self.reads += 1
        self.last_query = kwargs
        if self.error:
            raise self.error
        return list(self.replies)


def _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync.sqlite", sent_from=ACCOUNT):
    monkeypatch.setattr(mail, "gmail", lambda: fake)
    monkeypatch.setattr(mail, "configured_mailbox", lambda: sent_from)
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="live", db=db)))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    draft = new_draft(client)
    sent = client.post(f"/api/drafts/{draft['id']}/approve-send", json={"expectedRevision": draft["revision"]}, headers=AUTH).json()["send"]
    assert sent["status"] == "sent" and sent["senderMailbox"] == sent_from
    return client, sent


def _reply(sent, message_id="r-9", sender=None, body="We confirm 20,000 cartons at your dock on 21 December.", thread="t-100"):
    return mail.ReplyMessage(message_id=message_id, thread_id=thread, sender=sender or sent["recipient"],
                             received_at="2026-12-12T11:30:00", subject=f"Re: {sent['subject']}", body=body)


def test_sync_files_a_gmail_reply_once_for_review(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake)
    fake.replies = [_reply(sent)]
    url = f"/api/cases/{CARTON_ID}/replies/sync"
    first = client.post(url, json={"sendId": sent["id"]}, headers=AUTH)
    assert first.status_code == 200, first.text
    (proposal,) = first.json()["proposals"]
    assert proposal["source"] == "gmail_metadata" and proposal["sendId"] == sent["id"]
    assert proposal["sender"] == sent["recipient"] and proposal["receivedAt"] == "2026-12-12T11:30:00"
    assert proposal["state"] == "needs_review"  # no model extraction offline; a person reviews it
    assert fake.last_query["chase_reference"] == sent["chaseReference"] and fake.last_query["sender"] == sent["recipient"]
    second = client.post(url, json={"sendId": sent["id"]}, headers=AUTH).json()["proposals"]
    assert [p["id"] for p in second] == [proposal["id"]]
    assert fake.last_query["skip_ids"] == {"r-9"}  # the repeat check does not download it again
    fake.replies = []  # nothing new in the mailbox: the reply on file is still reported
    assert [p["id"] for p in client.post(url, json={"sendId": sent["id"]}, headers=AUTH).json()["proposals"]] == [proposal["id"]]
    assert len(client.get(f"/api/cases/{CARTON_ID}").json()["proposals"]) == 1
    assert len(fake.sent) == 1  # reading never sends


def test_sync_ignores_mail_from_another_sender(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-other.sqlite")
    fake.replies = [_reply(sent, sender="someone.else@example.invalid")]
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH)
    assert r.status_code == 200 and r.json()["proposals"] == []


def test_a_reply_in_another_thread_needs_review(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-thread.sqlite")
    fake.replies = [_reply(sent, thread="t-other")]
    (p,) = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH).json()["proposals"]
    assert p["state"] == "needs_review" and "different Gmail thread" in p["reason"]


def test_sync_refuses_a_different_mailbox(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail(mailbox="other@example.invalid")
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-mismatch.sqlite")
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "mailbox_mismatch"
    assert fake.reads == 0  # refused without fetching mail


def test_sync_without_a_configured_mailbox_is_unavailable(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-none.sqlite")
    fake.mailbox = None
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "mailbox_unavailable" and fake.reads == 0


def test_a_sign_in_problem_during_sync_is_unavailable(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-signin.sqlite")
    fake.error = mail.MailNotConfigured("The registered Gmail mailbox is not signed in")
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "mailbox_unavailable"


def test_sync_needs_a_confirmed_send(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-unconfirmed.sqlite")
    conn = connect(make_settings(tmp_path, data_dir, mode="live", db="sync-unconfirmed.sqlite").db_path)
    conn.execute("UPDATE sends SET status = 'delivery_unknown' WHERE id = ?", (sent["id"],))
    conn.close()
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "send_not_confirmed" and fake.reads == 0


def test_a_reply_pasted_earlier_is_not_filed_twice(tmp_path, data_dir, monkeypatch):
    fake = FakeGmail()
    client, sent = _live_sent(tmp_path, data_dir, monkeypatch, fake, db="sync-paste.sqlite")
    reply = _reply(sent)
    pasted = client.post(f"/api/cases/{CARTON_ID}/replies", headers=AUTH, json={
        "sendId": sent["id"], "sender": reply.sender, "receivedAt": reply.received_at, "body": reply.body,
        "pastedMessageReference": None}).json()
    fake.replies = [reply]
    (p,) = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": sent["id"]}, headers=AUTH).json()["proposals"]
    assert p["id"] == pasted["id"] and p["source"] == "user_attested"
    assert len(client.get(f"/api/cases/{CARTON_ID}").json()["proposals"]) == 1


def test_sync_is_live_only(tmp_path, data_dir):
    client = TestClient(create_app(make_settings(tmp_path, data_dir, mode="replay", db="sync-replay.sqlite")))
    client.post("/api/data/refresh", json={"source": "local"}, headers=AUTH)
    r = client.post(f"/api/cases/{CARTON_ID}/replies/sync", json={"sendId": "snd-x"}, headers=AUTH)
    assert r.status_code == 409 and r.json()["code"] == "live_only"


# ---------------------------------------------------------------- supplier loop additions (checkpoint E)

def test_a_reminder_is_sent_in_the_thread_and_skips_the_lookup():
    caller = FakeCaller(send_gmail_message=(False, "Email sent! Message ID: m-2"))
    result = adapter(caller).send(to="s@example.invalid", subject="Re: PO", body="b", thread_id="t-9")
    assert (result.message_id, result.thread_id) == ("m-2", "t-9")
    assert caller.calls[0][1]["thread_id"] == "t-9" and caller.count("search_gmail_messages") == 0


def test_a_first_send_carries_no_thread_id():
    caller = FakeCaller(send_gmail_message=(False, "Email sent! Message ID: m-1"),
                        search_gmail_messages=(False, search_text(("m-1", "t-1", "PO", "agent", "Sat, 12 Dec 2026 10:00:00 +0000"))))
    adapter(caller).send(to="s@example.invalid", subject="PO", body="b")
    assert "thread_id" not in caller.calls[0][1]


def test_list_replies_keeps_the_to_header():
    caller = FakeCaller(
        search_gmail_messages=(False, search_text(("r-1", "t-1", "Re: PO", "s@example.invalid", "Sat, 12 Dec 2026 10:50:31 +0000"))),
        get_gmail_message_content=(False, message_text("r-1", "Re: PO", "Kim <s@example.invalid>", "Sat, 12 Dec 2026 10:50:31 +0000", "Confirmed.")))
    reply = adapter(caller).list_replies(chase_reference="PO", sender="s@example.invalid", since="2026-12-12T11:00:00")[0]
    assert reply.to == "agent@example.invalid" and reply.body == "Confirmed."
