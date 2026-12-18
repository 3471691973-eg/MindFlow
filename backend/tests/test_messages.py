import uuid
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.external_messages.models import ExternalMessage, MessageSource
from tests.auth_helpers import authorize_conversation, client_user

INGEST = "/api/v1/messages/ingest"
LIST = "/api/v1/messages/"
SYNC = "/api/v1/messages/sync-records"


def payload_item(**overrides):
    item = {
        "client_message_id": str(uuid.uuid4()),
        "external_id": "dws:msg-1",
        "conversation_id": "cid-1",
        "conversation_type": "group",
        "conversation_title": "项目群",
        "sender_id": "user-1",
        "sender_name": "张三",
        "content": "明天上午 10 点评审",
        "content_type": "text",
        "received_at": "2026-12-14T09:31:00Z",
        "metadata": {"source": "dws"},
        "attachments": [],
    }
    item.update(overrides)
    return item


def ingest(client, items, source="dingtalk"):
    user = client_user(client)
    if user is not None and source in {"dingtalk", "feishu"}:
        for item in items:
            cid = item.get("conversation_id")
            if cid:
                authorize_conversation(user, cid, source)
    return client.post(INGEST, {"source": source, "items": items}, format="json")


@pytest.mark.django_db
def test_ingest_creates_message_and_source(auth_client, user):
    response = ingest(auth_client, [payload_item()])

    assert response.status_code == 200
    body = response.json()
    assert body["accepted"] == 1
    assert body["duplicates"] == 0
    assert body["rejected"] == 0
    assert body["results"][0]["status"] == "created"
    message = ExternalMessage.objects.get(user=user)
    assert message.content == "明天上午 10 点评审"
    assert message.conversation_type == "group"
    assert message.source.kind == "dingtalk"
    assert message.ai_status == "pending"


@pytest.mark.django_db
def test_ingest_external_id_is_idempotent(auth_client, user):
    first = payload_item()
    assert ingest(auth_client, [first]).json()["accepted"] == 1
    second = payload_item(client_message_id=str(uuid.uuid4()))
    body = ingest(auth_client, [second]).json()

    assert body["accepted"] == 0
    assert body["duplicates"] == 1
    assert body["results"][0]["status"] == "duplicate"
    assert ExternalMessage.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_ingest_client_message_id_is_idempotent(auth_client, user):
    client_id = str(uuid.uuid4())
    assert ingest(auth_client, [payload_item(client_message_id=client_id)]).json()["accepted"] == 1
    body = ingest(
        auth_client,
        [payload_item(client_message_id=client_id, external_id="dws:msg-2")],
    ).json()

    assert body["duplicates"] == 1
    assert ExternalMessage.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_ingest_rejects_invalid_items_without_failing_batch(auth_client, user):
    bad = payload_item(content="")
    good = payload_item(external_id="dws:good")
    body = ingest(auth_client, [bad, good]).json()

    assert body["accepted"] == 1
    assert body["rejected"] == 1
    assert body["results"][0]["status"] == "rejected"
    assert body["results"][1]["status"] == "created"
    assert ExternalMessage.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_ingest_rejects_unsupported_source(auth_client):
    response = ingest(auth_client, [payload_item()], source="unknown")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.django_db
def test_list_and_detail_are_user_isolated(auth_client, other_auth_client, user):
    created = ingest(auth_client, [payload_item()]).json()["results"][0]["id"]

    own = auth_client.get(f"/api/v1/messages/{created}")
    assert own.status_code == 200
    assert own.json()["content"] == "明天上午 10 点评审"

    other = other_auth_client.get(f"/api/v1/messages/{created}")
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "MESSAGE_NOT_FOUND"

    listing = other_auth_client.get(LIST).json()
    assert listing["count"] == 0


@pytest.mark.django_db
def test_list_filters_and_pagination(auth_client):
    base = timezone.now()
    for index in range(3):
        ingest(
            auth_client,
            [
                payload_item(
                    external_id=f"dws:{index}",
                    conversation_id="cid-a" if index < 2 else "cid-b",
                    content=f"message {index}",
                    received_at=(base - timedelta(minutes=index)).isoformat(),
                )
            ],
        )

    filtered = auth_client.get(f"{LIST}?conversation_id=cid-a&page_size=1").json()
    assert filtered["count"] == 2
    assert len(filtered["results"]) == 1

    searched = auth_client.get(f"{LIST}?search=message%202").json()
    assert searched["count"] == 1
    assert searched["results"][0]["content"] == "message 2"


@pytest.mark.django_db
def test_sync_record_create_and_detail(auth_client, other_auth_client):
    response = auth_client.post(
        SYNC,
        {
            "source": "dingtalk",
            "mode": "history",
            "conversation_id": "cid-1",
            "status": "partial",
            "cursor": {"nextCursor": 123},
            "items_fetched": 10,
            "items_created": 8,
            "duplicates": 2,
            "failures": 1,
            "complete": False,
            "error_code": "messages_list_incomplete",
            "error_message": "分页未完成",
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["source"] == "dingtalk"
    assert body["status"] == "partial"
    assert body["complete"] is False
    sync_id = body["id"]

    own = auth_client.get(f"{SYNC}/{sync_id}")
    assert own.status_code == 200
    other = other_auth_client.get(f"{SYNC}/{sync_id}")
    assert other.status_code == 404
    assert other.json()["error"]["code"] == "SYNC_NOT_FOUND"


@pytest.mark.django_db
def test_ingest_creates_source_per_user_and_kind(auth_client, other_auth_client, user, other_user):
    ingest(auth_client, [payload_item()])
    ingest(other_auth_client, [payload_item(external_id="dws:other")])

    assert MessageSource.objects.filter(user=user, kind="dingtalk").count() == 1
    assert MessageSource.objects.filter(user=other_user, kind="dingtalk").count() == 1
