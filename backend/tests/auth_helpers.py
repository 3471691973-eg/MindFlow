from __future__ import annotations

from apps.external_messages.models import (
    ConversationAuthorization,
    MessageSource,
)


def authorize_conversation(
    user,
    conversation_id: str = "cid-1",
    source_kind: str = "dingtalk",
    *,
    collection: bool = True,
    upload: bool = True,
    ai: bool = True,
):
    """Test helper: create an explicitly authorized conversation record."""
    source, _ = MessageSource.objects.get_or_create(
        user=user, kind=source_kind, name="钉钉（DWS）" if source_kind == "dingtalk" else source_kind
    )
    auth, _ = ConversationAuthorization.objects.get_or_create(
        user=user,
        source=source,
        conversation_id=conversation_id,
    )
    auth.status = ConversationAuthorization.Status.AUTHORIZED
    auth.is_available = True
    auth.collection_enabled = collection
    auth.upload_enabled = upload and collection
    auth.ai_analysis_enabled = ai and upload and collection
    auth.save()
    return auth


def client_user(client):
    return getattr(getattr(client, "handler", None), "_force_user", None)
