from __future__ import annotations

from rest_framework import serializers

from .models import Project


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = [
            "id",
            "name",
            "description",
            "goals",
            "status",
            "keywords",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate_name(self, value: str) -> str:
        name = (value or "").strip()
        if not name:
            raise serializers.ValidationError("项目名称不能为空")
        return name[:200]

    def validate_keywords(self, value):
        if value is None:
            return []
        cleaned = []
        for item in value:
            keyword = str(item).strip()[:50]
            if keyword and keyword not in cleaned:
                cleaned.append(keyword)
        if len(cleaned) > 20:
            raise serializers.ValidationError("keywords 最多 20 个")
        return cleaned
