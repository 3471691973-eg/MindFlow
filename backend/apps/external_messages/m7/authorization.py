"""Per-conversation collection/upload/AI authorization (backend authoritative)."""

from __future__ import annotations

from django.db import transaction
from django.utils import timezone

from apps.common import error_codes
from apps.common.exceptions import AppError

from ..models import (
    AnalysisRun,
    ConversationAuthorization,
    ConversationAuthorizationEvent,
    ConversationContext,
    MessageSource,
)

CONVERSATION_SOURCE_KINDS = {
    MessageSource.Kind.DINGTALK,
    MessageSource.Kind.FEISHU,
}
MAX_SYNC_CONVERSATIONS = 500


def is_conversation_source(kind: str | None) -> bool:
    return (kind or "") in CONVERSATION_SOURCE_KINDS


def snapshot(auth: ConversationAuthorization) -> dict:
    perms = permissions_for(auth)
    return {
        "status": auth.effective_status,
        "authorization_status": auth.status,
        "is_available": auth.is_available,
        "collection_enabled": auth.collection_enabled,
        "upload_enabled": auth.upload_enabled,
        "ai_analysis_enabled": auth.ai_analysis_enabled,
        "effective_collection": perms["collection"],
        "effective_upload": perms["upload"],
        "effective_ai_analysis": perms["ai_analysis"],
        "authorized_at": auth.authorized_at.isoformat() if auth.authorized_at else None,
        "paused_at": auth.paused_at.isoformat() if auth.paused_at else None,
        "revoked_at": auth.revoked_at.isoformat() if auth.revoked_at else None,
    }


def permissions_for(auth: ConversationAuthorization | None) -> dict:
    if auth is None or not auth.is_available or auth.status != ConversationAuthorization.Status.AUTHORIZED:
        return {"collection": False, "upload": False, "ai_analysis": False}
    collection = bool(auth.collection_enabled)
    upload = collection and bool(auth.upload_enabled)
    ai_analysis = upload and bool(auth.ai_analysis_enabled)
    return {
        "collection": collection,
        "upload": upload,
        "ai_analysis": ai_analysis,
    }


def _event(
    auth: ConversationAuthorization,
    action: str,
    *,
    before: dict | None = None,
    after: dict | None = None,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorizationEvent:
    return ConversationAuthorizationEvent.objects.create(
        user=auth.user,
        authorization=auth,
        source_kind=auth.source.kind,
        conversation_id=auth.conversation_id,
        action=action,
        actor=actor,
        before=before or {},
        after=after or snapshot(auth),
        reason=(reason or "")[:300],
    )


def _get_source(user, source_kind: str) -> MessageSource:
    if not is_conversation_source(source_kind):
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="不支持的会话来源",
            status=400,
        )
    from ..services import get_or_create_source

    return get_or_create_source(user, source_kind)


def _lookup(user, source_kind: str, conversation_id: str | None):
    if not conversation_id:
        return None
    return (
        ConversationAuthorization.objects.select_related("source", "user")
        .filter(
            user=user,
            source__kind=source_kind,
            conversation_id=conversation_id,
        )
        .first()
    )


def authorization_for_message(user, message):
    if not is_conversation_source(message.source.kind):
        return None
    return _lookup(user, message.source.kind, message.conversation_id)


def is_collection_allowed(user, source_kind: str, conversation_id: str | None) -> bool:
    if not is_conversation_source(source_kind):
        return True
    auth = _lookup(user, source_kind, conversation_id)
    return permissions_for(auth)["collection"]


def is_upload_allowed(user, source_kind: str, conversation_id: str | None) -> bool:
    if not is_conversation_source(source_kind):
        return True
    if not conversation_id:
        return False
    auth = _lookup(user, source_kind, conversation_id)
    return permissions_for(auth)["upload"]


def is_ai_analysis_allowed(user, source_kind: str, conversation_id: str | None) -> bool:
    if not is_conversation_source(source_kind):
        return True
    if not conversation_id:
        return False
    auth = _lookup(user, source_kind, conversation_id)
    return permissions_for(auth)["ai_analysis"]


def _lock_lookup(user_id, source_kind: str, conversation_id: str | None):
    """Lock the authorization row inside the current transaction.

    Permission checks that guard side effects (ingest, scheduling, persistence)
    must run under this lock so a concurrent revoke/pause either commits first
    (and the side effect is rejected) or waits until after the side effect.
    """
    if not is_conversation_source(source_kind) or not conversation_id:
        return None
    return (
        ConversationAuthorization.objects.select_for_update()
        .select_related("source", "user")
        .filter(
            user_id=user_id,
            source__kind=source_kind,
            conversation_id=conversation_id,
        )
        .first()
    )


def lock_upload_allowed(user_id, source_kind: str, conversation_id: str | None) -> bool:
    if not is_conversation_source(source_kind):
        return True
    if not conversation_id:
        return False
    return permissions_for(_lock_lookup(user_id, source_kind, conversation_id))["upload"]


def lock_ai_analysis_allowed(
    user_id, source_kind: str, conversation_id: str | None
) -> bool:
    if not is_conversation_source(source_kind):
        return True
    if not conversation_id:
        return False
    return permissions_for(_lock_lookup(user_id, source_kind, conversation_id))["ai_analysis"]


def denial_reason(user, source_kind: str, conversation_id: str | None, permission: str) -> str:
    if not is_conversation_source(source_kind):
        return ""
    if not conversation_id:
        return "缺少会话标识"
    auth = _lookup(user, source_kind, conversation_id)
    if auth is None:
        return "会话未授权"
    if not auth.is_available:
        return "会话当前不可用"
    if auth.status == ConversationAuthorization.Status.UNAUTHORIZED:
        return "会话未授权"
    if auth.status == ConversationAuthorization.Status.PAUSED:
        return "会话授权已暂停"
    if auth.status == ConversationAuthorization.Status.REVOKED:
        return "会话授权已撤销"
    perms = permissions_for(auth)
    if permission == "upload" and not perms["upload"]:
        return "会话未授权上传或采集权限未开启"
    if permission == "ai_analysis" and not perms["ai_analysis"]:
        return "会话未授权 AI 分析或上传权限未开启"
    if permission == "collection" and not perms["collection"]:
        return "会话未授权采集"
    return "权限不足"


def assert_ai_analysis_allowed(user, source_kind: str, conversation_id: str | None) -> None:
    if is_ai_analysis_allowed(user, source_kind, conversation_id):
        return
    raise AppError(
        code=error_codes.CONVERSATION_PERMISSION_DENIED,
        message=denial_reason(user, source_kind, conversation_id, "ai_analysis")
        or "会话未授权 AI 分析",
        status=403,
    )


def _validate_flags(collection: bool, upload: bool, ai: bool) -> None:
    if upload and not collection:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="上传权限需要先开启采集权限",
            status=400,
        )
    if ai and not upload:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="AI 分析权限需要先开启上传权限",
            status=400,
        )
    if ai and not collection:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message="AI 分析权限需要先开启采集和上传权限",
            status=400,
        )


def _cancel_active_runs(
    auth: ConversationAuthorization, *, error_code: str, message: str
) -> int:
    now = timezone.now()
    runs = AnalysisRun.objects.filter(
        user=auth.user,
        source=auth.source,
        conversation_id=auth.conversation_id,
        status__in=AnalysisRun.ACTIVE_STATUSES,
    )
    count = 0
    for run in runs:
        run.status = AnalysisRun.Status.FAILED
        run.error_code = error_code[:50]
        run.error_message = message[:500]
        run.finished_at = now
        run.result_summary = {
            **(run.result_summary or {}),
            "permission_denied": True,
        }
        run.save(
            update_fields=[
                "status",
                "error_code",
                "error_message",
                "finished_at",
                "result_summary",
                "updated_at",
            ]
        )
        count += 1
    if count:
        ConversationContext.objects.filter(
            user=auth.user,
            source=auth.source,
            conversation_id=auth.conversation_id,
        ).update(
            pending_analysis=False,
            pending_message_count=0,
            updated_at=now,
        )
    return count


def register_conversations(
    user,
    source_kind: str,
    conversations: list[dict],
    *,
    complete: bool = True,
    actor: str = "user",
) -> list[ConversationAuthorization]:
    source = _get_source(user, source_kind)
    if len(conversations) > MAX_SYNC_CONVERSATIONS:
        raise AppError(
            code=error_codes.VALIDATION_ERROR,
            message=f"一次最多同步 {MAX_SYNC_CONVERSATIONS} 个会话",
            status=400,
        )
    seen_ids: set[str] = set()
    results: list[ConversationAuthorization] = []
    with transaction.atomic():
        existing_map = {
            auth.conversation_id: auth
            for auth in ConversationAuthorization.objects.select_for_update()
            .select_related("source", "user")
            .filter(user=user, source=source)
        }
        for raw in conversations:
            conversation_id = str(raw.get("conversation_id") or "").strip()[:255]
            if not conversation_id:
                continue
            if conversation_id in seen_ids:
                continue
            seen_ids.add(conversation_id)
            name = str(raw.get("name") or "").strip()[:255]
            conv_type = str(raw.get("type") or "unknown").strip().lower()
            if conv_type not in {
                choice for choice, _ in ConversationAuthorization._meta.get_field(
                    "conversation_type"
                ).choices
            }:
                conv_type = "unknown"
            available = bool(raw.get("available", True))
            auth = existing_map.get(conversation_id)
            if auth is None:
                auth = ConversationAuthorization.objects.create(
                    user=user,
                    source=source,
                    conversation_id=conversation_id,
                    conversation_name=name,
                    conversation_type=conv_type,
                    status=ConversationAuthorization.Status.UNAUTHORIZED,
                    is_available=available,
                    collection_enabled=False,
                    upload_enabled=False,
                    ai_analysis_enabled=False,
                )
                _event(auth, ConversationAuthorizationEvent.Action.CREATED, actor=actor)
            else:
                changed_fields = []
                if name and auth.conversation_name != name:
                    auth.conversation_name = name
                    changed_fields.append("conversation_name")
                if conv_type != "unknown" and auth.conversation_type != conv_type:
                    auth.conversation_type = conv_type
                    changed_fields.append("conversation_type")
                if auth.is_available != available:
                    auth.is_available = available
                    changed_fields.append("is_available")
                    _event(
                        auth,
                        (
                            ConversationAuthorizationEvent.Action.RESTORED
                            if available
                            else ConversationAuthorizationEvent.Action.UNAVAILABLE
                        ),
                        reason="DWS 会话可用性变化",
                        actor=actor,
                    )
                    if not available:
                        _cancel_active_runs(
                            auth,
                            error_code=error_codes.CONVERSATION_PERMISSION_DENIED,
                            message="会话当前不可用，已阻止后续处理",
                        )
                if changed_fields:
                    changed_fields.append("updated_at")
                    auth.save(update_fields=changed_fields)
            results.append(auth)

        if complete:
            missing = [
                auth
                for conv_id, auth in existing_map.items()
                if conv_id not in seen_ids and auth.is_available
            ]
            for auth in missing:
                auth.is_available = False
                auth.save(update_fields=["is_available", "updated_at"])
                _event(
                    auth,
                    ConversationAuthorizationEvent.Action.UNAVAILABLE,
                    reason="DWS 会话列表中不可见",
                    actor=actor,
                )
                _cancel_active_runs(
                    auth,
                    error_code=error_codes.CONVERSATION_PERMISSION_DENIED,
                    message="会话当前不可用，已阻止后续处理",
                )
    return results


def _ensure_owned(user, auth: ConversationAuthorization) -> None:
    if auth.user_id != user.id:
        raise AppError(
            code=error_codes.AUTHORIZATION_NOT_FOUND,
            message="会话授权不存在",
            status=404,
        )


def _lock_owned(user, auth: ConversationAuthorization) -> ConversationAuthorization:
    locked = (
        ConversationAuthorization.objects.select_for_update()
        .select_related("source", "user")
        .filter(pk=auth.pk)
        .first()
    )
    if locked is None or locked.user_id != user.id:
        raise AppError(
            code=error_codes.AUTHORIZATION_NOT_FOUND,
            message="会话授权不存在",
            status=404,
        )
    return locked


@transaction.atomic
def update_permissions(
    user,
    auth: ConversationAuthorization,
    data: dict,
    *,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorization:
    auth = _lock_owned(user, auth)
    if auth.status not in {
        ConversationAuthorization.Status.AUTHORIZED,
        ConversationAuthorization.Status.PAUSED,
    }:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="请先授权该会话后再修改权限",
            status=409,
        )
    before = snapshot(auth)
    requested_collection = bool(data["collection_enabled"]) if "collection_enabled" in data else auth.collection_enabled
    requested_upload = bool(data["upload_enabled"]) if "upload_enabled" in data else auth.upload_enabled
    requested_ai = bool(data["ai_analysis_enabled"]) if "ai_analysis_enabled" in data else auth.ai_analysis_enabled

    if not requested_collection:
        if data.get("upload_enabled") is True:
            _validate_flags(False, True, False)
        if data.get("ai_analysis_enabled") is True:
            _validate_flags(False, False, True)
        requested_upload = False
        requested_ai = False
    else:
        if not requested_upload:
            if data.get("ai_analysis_enabled") is True:
                _validate_flags(True, False, True)
            requested_ai = False
        _validate_flags(requested_collection, requested_upload, requested_ai)

    changed = (
        auth.collection_enabled != requested_collection
        or auth.upload_enabled != requested_upload
        or auth.ai_analysis_enabled != requested_ai
    )
    if changed:
        auth.collection_enabled = requested_collection
        auth.upload_enabled = requested_upload
        auth.ai_analysis_enabled = requested_ai
        auth.save(
            update_fields=[
                "collection_enabled",
                "upload_enabled",
                "ai_analysis_enabled",
                "updated_at",
            ]
        )
        _event(
            auth,
            ConversationAuthorizationEvent.Action.UPDATED,
            before=before,
            after=snapshot(auth),
            reason=reason,
            actor=actor,
        )
        if not permissions_for(auth)["ai_analysis"]:
            _cancel_active_runs(
                auth,
                error_code=error_codes.CONVERSATION_PERMISSION_DENIED,
                message="会话 AI 分析权限已关闭，已阻止后续处理",
            )
    return auth


@transaction.atomic
def grant(
    user,
    auth: ConversationAuthorization,
    data: dict,
    *,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorization:
    auth = _lock_owned(user, auth)
    if not auth.is_available:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="会话当前不可用，无法授权",
            status=409,
        )
    before = snapshot(auth)
    collection = bool(data.get("collection_enabled", True))
    upload = bool(data.get("upload_enabled", False))
    ai = bool(data.get("ai_analysis_enabled", False))
    _validate_flags(collection, upload, ai)
    auth.status = ConversationAuthorization.Status.AUTHORIZED
    auth.collection_enabled = collection
    auth.upload_enabled = upload
    auth.ai_analysis_enabled = ai
    now = timezone.now()
    auth.authorized_at = now
    auth.paused_at = None
    auth.revoked_at = None
    auth.save(
        update_fields=[
            "status",
            "collection_enabled",
            "upload_enabled",
            "ai_analysis_enabled",
            "authorized_at",
            "paused_at",
            "revoked_at",
            "updated_at",
        ]
    )
    _event(
        auth,
        ConversationAuthorizationEvent.Action.GRANTED,
        before=before,
        after=snapshot(auth),
        reason=reason,
        actor=actor,
    )
    return auth


@transaction.atomic
def pause(
    user,
    auth: ConversationAuthorization,
    *,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorization:
    auth = _lock_owned(user, auth)
    if auth.status == ConversationAuthorization.Status.PAUSED:
        return auth
    if auth.status != ConversationAuthorization.Status.AUTHORIZED:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="只有已授权会话可以暂停",
            status=409,
        )
    before = snapshot(auth)
    auth.status = ConversationAuthorization.Status.PAUSED
    auth.paused_at = timezone.now()
    auth.save(update_fields=["status", "paused_at", "updated_at"])
    _event(
        auth,
        ConversationAuthorizationEvent.Action.PAUSED,
        before=before,
        after=snapshot(auth),
        reason=reason,
        actor=actor,
    )
    _cancel_active_runs(
        auth,
        error_code=error_codes.CONVERSATION_PERMISSION_DENIED,
        message="会话授权已暂停，已阻止后续处理",
    )
    return auth


@transaction.atomic
def resume(
    user,
    auth: ConversationAuthorization,
    *,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorization:
    auth = _lock_owned(user, auth)
    if auth.status == ConversationAuthorization.Status.AUTHORIZED:
        return auth
    if auth.status != ConversationAuthorization.Status.PAUSED:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="只有已暂停会话可以恢复",
            status=409,
        )
    if not auth.is_available:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="会话当前不可用，无法恢复",
            status=409,
        )
    if not auth.collection_enabled:
        raise AppError(
            code=error_codes.CONVERSATION_STATE_INVALID,
            message="请重新授权以开启采集权限",
            status=409,
        )
    before = snapshot(auth)
    auth.status = ConversationAuthorization.Status.AUTHORIZED
    auth.paused_at = None
    auth.save(update_fields=["status", "paused_at", "updated_at"])
    _event(
        auth,
        ConversationAuthorizationEvent.Action.RESUMED,
        before=before,
        after=snapshot(auth),
        reason=reason,
        actor=actor,
    )
    return auth


@transaction.atomic
def revoke(
    user,
    auth: ConversationAuthorization,
    *,
    reason: str = "",
    actor: str = "user",
) -> ConversationAuthorization:
    auth = _lock_owned(user, auth)
    if auth.status == ConversationAuthorization.Status.REVOKED:
        return auth
    before = snapshot(auth)
    auth.status = ConversationAuthorization.Status.REVOKED
    auth.collection_enabled = False
    auth.upload_enabled = False
    auth.ai_analysis_enabled = False
    auth.paused_at = None
    auth.revoked_at = timezone.now()
    auth.save(
        update_fields=[
            "status",
            "collection_enabled",
            "upload_enabled",
            "ai_analysis_enabled",
            "paused_at",
            "revoked_at",
            "updated_at",
        ]
    )
    _event(
        auth,
        ConversationAuthorizationEvent.Action.REVOKED,
        before=before,
        after=snapshot(auth),
        reason=reason,
        actor=actor,
    )
    _cancel_active_runs(
        auth,
        error_code=error_codes.CONVERSATION_PERMISSION_DENIED,
        message="会话授权已撤销，已阻止后续处理",
    )
    return auth
