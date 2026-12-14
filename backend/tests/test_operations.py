from datetime import timedelta

import pytest
from django.test import override_settings
from django.utils import timezone

from apps.ai.models import Conversation, Message
from apps.memory.models import MemoryEntry, MemoryOperation
from apps.memory.services import operations
from apps.memory.services import write as write_service


def make_message(user, content="我喜欢结论先行的回答"):
    conversation = Conversation.objects.create(user=user, title="ops", model="fake")
    return Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.USER,
        content=content,
        status=Message.Status.COMPLETED,
    )


def candidate(text="用户偏好结论先行的回答", evidence="我喜欢结论先行的回答"):
    return {
        "category": "preference",
        "text": text,
        "keywords": ["结论先行", "偏好", "回答"],
        "importance": 8,
        "evidence": evidence,
        "basis": "explicit",
        "scope": "self",
        "relation_hint": "",
        "temporal_context": "",
    }


@pytest.mark.django_db
def test_enqueue_is_idempotent(user):
    message = make_message(user)
    first = operations.enqueue_candidate(
        user=user, candidate=candidate(), source_message=message, source_content=message.content
    )
    second = operations.enqueue_candidate(
        user=user, candidate=candidate(), source_message=message, source_content=message.content
    )
    assert first.id == second.id
    assert MemoryOperation.objects.filter(user=user).count() == 1


@pytest.mark.django_db
def test_operation_executes_and_is_not_repeated(user):
    message = make_message(user)
    operations.enqueue_candidate(
        user=user, candidate=candidate(), source_message=message, source_content=message.content
    )
    stats = operations.process_pending_operations()
    assert stats["claimed"] == 1
    assert stats["succeeded"] == 1
    assert MemoryEntry.objects.filter(user=user).count() == 1

    again = operations.process_pending_operations()
    assert again["claimed"] == 0
    assert MemoryEntry.objects.filter(user=user).count() == 1


@pytest.mark.django_db
@override_settings(MEMORY_OPERATION_MAX_ATTEMPTS=2)
def test_failed_operation_retries_until_max(user, monkeypatch):
    message = make_message(user)
    op = operations.enqueue_candidate(
        user=user, candidate=candidate(), source_message=message, source_content=message.content
    )

    def boom(_op):
        raise RuntimeError("boom")

    monkeypatch.setattr(operations, "execute_operation", boom)

    first = operations.process_pending_operations()
    assert first["failed"] == 1
    op.refresh_from_db()
    assert op.status == MemoryOperation.Status.FAILED
    assert op.attempts == 1

    second = operations.process_pending_operations()
    assert second["failed"] == 1
    op.refresh_from_db()
    assert op.attempts == 2

    third = operations.process_pending_operations()
    assert third["claimed"] == 0


@pytest.mark.django_db
@override_settings(MEMORY_OPERATION_STALE_MINUTES=1)
def test_stale_processing_operation_is_recovered(user):
    message = make_message(user)
    op = operations.enqueue_candidate(
        user=user, candidate=candidate(), source_message=message, source_content=message.content
    )
    claimed = operations.claim_operation()
    assert claimed.id == op.id
    MemoryOperation.objects.filter(pk=op.pk).update(
        updated_at=timezone.now() - timedelta(minutes=2)
    )
    assert operations.recover_stale() == 1
    op.refresh_from_db()
    assert op.status == MemoryOperation.Status.PENDING


@pytest.mark.django_db
def test_archive_and_delete_operations(user):
    entry, _ = write_service.create_entry(
        user, text="用户喜欢喝咖啡", category="preference"
    )
    archive_op, _ = operations.enqueue(
        user=user,
        operation_type=MemoryOperation.OpType.ARCHIVE,
        payload={"entry_id": entry.id},
        idempotency_key="archive-1",
    )
    operations.process_operation(archive_op)
    entry.refresh_from_db()
    assert entry.status == MemoryEntry.Status.ARCHIVED

    delete_op, _ = operations.enqueue(
        user=user,
        operation_type=MemoryOperation.OpType.DELETE,
        payload={"entry_id": entry.id},
        idempotency_key="delete-1",
    )
    operations.process_operation(delete_op)
    entry.refresh_from_db()
    assert entry.deleted_at is not None
