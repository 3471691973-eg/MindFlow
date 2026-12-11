import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from django.db import close_old_connections
from django.test import override_settings

from apps.ai.models import Conversation, Message
from apps.ai.services.chat import ChatService
from apps.memory.models import MemoryCandidate, MemoryEntry, MemoryExtractionJob
from apps.memory.services.extraction_jobs import (
    claim_job,
    enqueue_extraction_job,
    process_pending_jobs,
    recover_stale_jobs,
)

from .fakes import FakeLLMClient


def candidate_json():
    return json.dumps(
        {
            "candidates": [
                {
                    "category": "preference",
                    "text": "用户喜欢喝咖啡",
                    "keywords": ["咖啡", "饮品"],
                    "importance": 7,
                    "evidence": "我喜欢喝咖啡",
                }
            ]
        },
        ensure_ascii=False,
    )


def make_message(user):
    conversation = Conversation.objects.create(user=user, title="worker", model="fake")
    return Message.objects.create(
        conversation=conversation,
        user=user,
        role=Message.Role.USER,
        content="我喜欢喝咖啡",
        status=Message.Status.COMPLETED,
    )


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True)
def test_chat_enqueues_without_waiting_for_second_llm_call(user):
    conversation = Conversation.objects.create(user=user, title="chat", model="fake")
    fake = FakeLLMClient(["第一轮回复", candidate_json()])
    service = ChatService(llm_client=fake)

    result = service.send_message(user=user, conversation=conversation, content="我喜欢喝咖啡")

    assert result.created is True
    assert len(fake.calls) == 1
    job = MemoryExtractionJob.objects.get(user=user)
    assert job.status == MemoryExtractionJob.Status.PENDING

    stats = process_pending_jobs(llm_client=fake)
    assert stats == {"claimed": 1, "succeeded": 1, "failed": 0}
    # An explicit first-person preference is auto-written; no confirmation needed.
    assert MemoryEntry.objects.filter(
        user=user, status=MemoryEntry.Status.ACTIVE
    ).count() == 1
    assert MemoryCandidate.objects.filter(user=user).count() == 0
    assert len(fake.calls) == 2


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True)
def test_enqueue_is_idempotent_for_the_same_user_message(user):
    message = make_message(user)
    first = enqueue_extraction_job(user, message)
    second = enqueue_extraction_job(user, message)

    assert first.id == second.id
    assert MemoryExtractionJob.objects.filter(user=user).count() == 1


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True, MEMORY_EXTRACTION_MAX_ATTEMPTS=2)
def test_failed_job_records_error_and_stops_at_max_attempts(user):
    message = make_message(user)
    job = enqueue_extraction_job(user, message)
    fake = FakeLLMClient(error=RuntimeError("extract failed"))

    first = process_pending_jobs(limit=1, llm_client=fake)
    assert first == {"claimed": 1, "succeeded": 0, "failed": 1}
    job.refresh_from_db()
    assert job.status == MemoryExtractionJob.Status.FAILED
    assert job.attempts == 1
    assert job.error_code

    second = process_pending_jobs(limit=1, llm_client=fake)
    assert second == {"claimed": 1, "succeeded": 0, "failed": 1}
    job.refresh_from_db()
    assert job.attempts == 2

    third = process_pending_jobs(limit=1, llm_client=fake)
    assert third == {"claimed": 0, "succeeded": 0, "failed": 0}


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True, MEMORY_EXTRACTION_STALE_MINUTES=1)
def test_stale_processing_job_is_recovered_and_reclaimable(user):
    from datetime import timedelta
    from django.utils import timezone

    message = make_message(user)
    job = enqueue_extraction_job(user, message)
    claimed = claim_job()
    assert claimed.id == job.id
    assert claimed.status == MemoryExtractionJob.Status.PROCESSING

    MemoryExtractionJob.objects.filter(pk=job.pk).update(
        updated_at=timezone.now() - timedelta(minutes=2)
    )
    assert recover_stale_jobs() == 1
    job.refresh_from_db()
    assert job.status == MemoryExtractionJob.Status.FAILED
    assert job.error_code == "WORKER_TIMEOUT"

    reclaimed = claim_job()
    assert reclaimed.id == job.id
    assert reclaimed.attempts == 2


@pytest.mark.django_db(transaction=True)
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=True)
def test_two_workers_do_not_claim_same_job(user):
    message = make_message(user)
    job = enqueue_extraction_job(user, message)

    def claim_once():
        try:
            return claim_job()
        finally:
            close_old_connections()

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: claim_once(), range(2)))

    claimed = [item for item in results if item is not None]
    assert len(claimed) == 1
    assert claimed[0].id == job.id


@pytest.mark.django_db
@override_settings(AI_MEMORY_EXTRACTION_ENABLED=False)
def test_disabled_extraction_does_not_create_job(user):
    message = make_message(user)
    assert enqueue_extraction_job(user, message) is None
    assert MemoryExtractionJob.objects.count() == 0
