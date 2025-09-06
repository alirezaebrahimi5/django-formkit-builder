
from django.contrib import admin
from .models import FormDefinition, FormResponse, FormStatusTrack

@admin.register(FormDefinition)
class FormDefinitionAdmin(admin.ModelAdmin):
    list_display = ("id", "name", "version", "title", "is_active")
    list_filter = ("name", "is_active")
    search_fields = ("name", "title")

@admin.register(FormResponse)
class FormResponseAdmin(admin.ModelAdmin):
    list_display = ("id", "form", "user", "status", "submitted_at", "updated_at")
    list_filter = ("status", "form__name")
    search_fields = ("user",)

@admin.register(FormStatusTrack)
class FormStatusTrackAdmin(admin.ModelAdmin):
    list_display = ("id", "form_id", "previous_status", "updated_status", "created_at")
    list_filter = ("previous_status", "updated_status")
