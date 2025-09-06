
from rest_framework import serializers
from .models import FormDefinition, FormResponse

class FormDefinitionSerializer(serializers.ModelSerializer):
    class Meta:
        model = FormDefinition
        fields = ["id", "name", "version", "title", "description", "schema", "is_active"]

class FormDefinitionCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = FormDefinition
        fields = ["id", "name", "title", "description", "schema"]

class FormResponseSerializer(serializers.ModelSerializer):
    form_name = serializers.CharField(source="form.name", read_only=True)

    class Meta:
        model = FormResponse
        fields = ["id", "form", "form_name", "user", "refer", "status", "currency_type", "payload", "submitted_at", "updated_at"]

class StatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=FormResponse.STATUS.choices)

class FormTypesSerializer(serializers.Serializer):
    form_types = serializers.ListField(
        child=serializers.ListField(child=serializers.CharField(), min_length=2, max_length=2),
        help_text="List of [value, label] pairs."
    )
