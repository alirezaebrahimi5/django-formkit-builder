
from typing import Any, Dict
from django.db import transaction
from rest_framework import viewsets, mixins, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated

from .models import FormDefinition, FormResponse
from .serializers import (
    FormDefinitionSerializer,
    FormDefinitionCreateSerializer,
    FormResponseSerializer,
    StatusUpdateSerializer,
    FormTypesSerializer,
)
from .utils import admin_permission, submit_permission

class FormDefinitionViewSet(mixins.CreateModelMixin,
                            mixins.ListModelMixin,
                            mixins.RetrieveModelMixin,
                            viewsets.GenericViewSet):
    queryset = FormDefinition.objects.all().order_by("name", "-version")
    serializer_class = FormDefinitionSerializer
    permission_classes = [admin_permission()]

    def get_serializer_class(self):
        if self.action == "create":
            return FormDefinitionCreateSerializer
        return super().get_serializer_class()

    def list(self, request, *args, **kwargs):
        name = request.query_params.get("name")
        qs = self.queryset
        if name:
            qs = qs.filter(name=name)
        return Response(FormDefinitionSerializer(qs, many=True).data)

    @action(detail=True, methods=["post"])
    def activate(self, request, pk=None):
        inst = self.get_object()
        FormDefinition.objects.filter(name=inst.name, is_active=True).exclude(pk=inst.pk).update(is_active=False)
        inst.is_active = True
        inst.save(update_fields=["is_active"])
        return Response({"ok": True, "id": inst.id, "active_version": inst.version})

    @action(detail=False, methods=["post"])
    def types(self, request):
        ser = FormTypesSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        types = ser.validated_data["form_types"]
        return Response({"ok": True, "form_types": types})


class FormResponseViewSet(mixins.RetrieveModelMixin,
                          mixins.ListModelMixin,
                          viewsets.GenericViewSet):
    queryset = FormResponse.objects.select_related("form").all().order_by("-submitted_at")
    serializer_class = FormResponseSerializer
    permission_classes = [IsAuthenticated]

    @action(detail=False, methods=["post"], url_path="submit/(?P<form_name>[^/.]+)",
            permission_classes=[submit_permission()])
    def submit(self, request, form_name: str = None):
        """
        Submit a complete payload for the current active form definition by name.
        This endpoint is intentionally minimal: it trusts the caller to validate fields
        against the schema. (You can build dynamic serializers on top using your schema.)
        """
        form_def = FormDefinition.active_for(form_name)
        if not form_def:
            return Response({"detail": "Active form not found."}, status=status.HTTP_404_NOT_FOUND)
        data = request.data or {}
        with transaction.atomic():
            resp = FormResponse.objects.create(
                form=form_def,
                user=request.user.id if request.user and request.user.is_authenticated else 0,
                refer=data.get("refer"),
                currency_type=data.get("currency_type"),
                payload=data.get("payload", {}),
                status=data.get("status") or FormResponse.STATUS.IN_QUEUE,
            )
        return Response(FormResponseSerializer(resp).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="status")
    def change_status(self, request, pk=None):
        inst = self.get_object()
        ser = StatusUpdateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        inst.status = ser.validated_data["status"]
        inst.save(update_fields=["status"])
        return Response({"ok": True, "id": inst.id, "status": inst.status})


# --- Analytics helpers & APIs -------------------------------------------------
from datetime import datetime
from typing import Optional
from django.utils.dateparse import parse_datetime, parse_date
from django.db.models import Count, Avg, DurationField, ExpressionWrapper, F, Q
from django.db.models.functions import TruncDate, TruncDay, TruncHour, ExtractDow

def _dt(s: Optional[str]):
    if not s:
        return None
    # try full datetime then date-only
    return parse_datetime(s) or (parse_date(s) and datetime.combine(parse_date(s), datetime.min.time()))

class AnalyticsPermission(admin_permission()):
    pass

class AnalyticsViewSet(viewsets.ViewSet):
    """Read-only analytics endpoints returning chart-ready series.
    Query params:
      - name: filter by form name
      - start, end: ISO date or datetime
    """
    permission_classes = [AnalyticsPermission]

    def _qs(self, request):
        name = request.query_params.get("name")
        start = _dt(request.query_params.get("start"))
        end = _dt(request.query_params.get("end"))
        qs = FormResponse.objects.select_related("form")
        if name:
            qs = qs.filter(form__name=name)
        if start:
            qs = qs.filter(submitted_at__gte=start)
        if end:
            qs = qs.filter(submitted_at__lte=end)
        return qs

    def overview(self, request):
        qs = self._qs(request)
        total = qs.count()
        by_status = list(qs.values("status").annotate(count=Count("id")).order_by("-count"))
        by_form = list(qs.values("form__name").annotate(count=Count("id")).order_by("-count"))
        return Response({
            "total_submissions": total,
            "by_status": by_status,
            "by_form": [{"name": r["form__name"], "count": r["count"]} for r in by_form],
        })

    def submissions_timeseries(self, request):
        """Bucketed daily timeseries: [{date: 'YYYY-MM-DD', count: N}, ...]"""
        qs = self._qs(request)
        rows = (qs
            .annotate(day=TruncDay("submitted_at"))
            .values("day")
            .annotate(count=Count("id"))
            .order_by("day"))
        return Response([{"date": r["day"].date().isoformat(), "count": r["count"]} for r in rows])

    def status_breakdown(self, request):
        """Current status distribution by day (stackable area charts)."""
        qs = self._qs(request)
        rows = (qs
            .annotate(day=TruncDay("submitted_at"))
            .values("day", "status")
            .annotate(count=Count("id"))
            .order_by("day", "status"))
        agg = {}
        for r in rows:
            d = r["day"].date().isoformat()
            agg.setdefault(d, {})[r["status"]] = r["count"]
        out = []
        for d, mp in sorted(agg.items()):
            item = {"date": d}
            item.update(mp)
            out.append(item)
        return Response(out)

    def transitions(self, request):
        """Average time (hours) between status changes recorded in FormStatusTrack."""
        from .models import FormStatusTrack
        qs = self._qs(request)
        st_qs = FormStatusTrack.objects.filter(form__in=qs.values("id"))
        rows = (st_qs
            .annotate(duration=ExpressionWrapper(F("created_at") - F("previous_status_set_at"),
                                                output_field=DurationField()))
            .values("previous_status", "updated_status")
            .annotate(avg=Avg("duration"))
            .order_by("-avg"))
        def to_hours(td):
            if td is None:
                return None
            return td.total_seconds() / 3600.0
        return Response([
            {
                "previous_status": r["previous_status"],
                "updated_status": r["updated_status"],
                "avg_hours": to_hours(r["avg"]),
            } for r in rows
        ])

    def completion_time(self, request):
        """Approximate 'completion' time: from first submission to earliest DONE update."""
        from .models import FormStatusTrack
        qs = self._qs(request)
        done_tracks = (FormStatusTrack.objects
                       .filter(form__in=qs.values("id"), updated_status="done")
                       .order_by("form_id", "created_at"))
        first_done = {}
        for t in done_tracks:
            if t.form_id not in first_done:
                first_done[t.form_id] = t

        data = []
        for resp in qs.only("id", "submitted_at"):
            dt = first_done.get(resp.id)
            if dt:
                diff = (dt.created_at - resp.submitted_at).total_seconds() / 3600.0
                data.append(diff)

        if not data:
            return Response({"count": 0, "avg_hours": None, "p50": None, "p90": None, "series": []})

        s = sorted(data)
        def pct(p):
            k = int(round((p/100.0)*(len(s)-1)))
            return s[k]
        avg = sum(s)/len(s)
        return Response({
            "count": len(s),
            "avg_hours": avg,
            "p50": pct(50),
            "p90": pct(90),
            "series": s
        })

    def hourly_heatmap(self, request):
        """Submissions by hour of day and day of week."""
        qs = self._qs(request)
        rows = (qs
            .annotate(h=TruncHour("submitted_at"))
            .annotate(hour=F("h__hour"))
            .annotate(dow=ExtractDow("submitted_at"))
            .values("dow", "hour")
            .annotate(count=Count("id"))
            .order_by("dow", "hour"))
        out = []
        for r in rows:
            hour = r.get("hour")
            if hour is None and "h" in r:
                hour = r["h"].hour
            out.append({"dow": int(r["dow"]), "hour": int(hour), "count": r["count"]})
        return Response(out)

    def forms_leaderboard(self, request):
        """Top forms by submission count."""
        qs = self._qs(request)
        rows = (qs.values("form__name")
                  .annotate(count=Count("id"))
                  .order_by("-count"))
        return Response([{"name": r["form__name"], "count": r["count"]} for r in rows])
