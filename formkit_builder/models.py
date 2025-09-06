
from django.db import models
from django.core.exceptions import ValidationError

class FormDefinition(models.Model):
    name = models.CharField(max_length=100, db_index=True)
    version = models.IntegerField(default=1)
    title = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    schema = models.JSONField(help_text="Define the form steps and fields")
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = (("name", "version"),)

    def __str__(self):
        return f"{self.name} v{self.version}: {self.title}"

    def save(self, *args, **kwargs):
        if self.pk:
            old = FormDefinition.objects.get(pk=self.pk)
            if old.schema != self.schema or old.title != self.title or old.description != self.description:
                old.is_active = False
                old.save(update_fields=["is_active"])
                self.pk = None
                self.version = old.version + 1
                self.is_active = True
        super().save(*args, **kwargs)

    @staticmethod
    def active_for(name: str):
        return FormDefinition.objects.filter(name=name, is_active=True).order_by("-version").first()


class FormResponse(models.Model):
    class STATUS(models.TextChoices):
        IN_QUEUE = "in_queue", "In Queue"
        SUGGESTED = "suggested", "Suggested"
        INTRODUCTION = "introduction", "Introduction"
        NEED_TO_COMPLETE = "need_to_complete", "Need to Complete"
        REFERRED = "referred", "Referred"
        DONE = "done", "Done"
        CANCELED = "canceled", "Canceled"

    class CURRENCY(models.TextChoices):
        IRR = "IRR", "Rial"
        EUR = "EUR", "Euro"
        GBP = "GBP", "Pound"

    form = models.ForeignKey(FormDefinition, on_delete=models.CASCADE, related_name="responses")
    user = models.BigIntegerField(help_text="External user id")
    refer = models.BigIntegerField(null=True, blank=True, help_text="Reference user ID")
    submitted_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    status = models.CharField(max_length=50, choices=STATUS.choices, default=STATUS.IN_QUEUE)
    currency_type = models.CharField(null=True, blank=True, max_length=10, choices=CURRENCY.choices)

    payload = models.JSONField(default=dict, blank=True)

    def save(self, *args, **kwargs):
        if self.pk:
            old = FormResponse.objects.get(pk=self.pk)
            if old.status != self.status:
                FormStatusTrack.objects.create(
                    form=self,
                    previous_status=old.status,
                    updated_status=self.status,
                    previous_status_set_at=old.updated_at,
                )
        super().save(*args, **kwargs)

    def is_for_user(self, user_pk: int) -> bool:
        return user_pk == self.user or (self.refer is not None and user_pk == self.refer)

    def has_refer(self) -> bool:
        return bool(self.refer)


class FormStatusTrack(models.Model):
    form = models.ForeignKey("formkit_builder.FormResponse", on_delete=models.CASCADE, related_name="status_tracks")
    previous_status = models.CharField(null=True, blank=True, max_length=255)
    updated_status = models.CharField(null=True, blank=True, max_length=255)
    previous_status_set_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    @property
    def change_status_duration(self):
        if self.previous_status_set_at:
            return self.created_at - self.previous_status_set_at
        return None
