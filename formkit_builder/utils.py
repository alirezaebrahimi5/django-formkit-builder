
from importlib import import_module
from django.conf import settings

DEFAULT_FORM_TYPES = [
    ("personal", "Personal"),
    ("couple", "Couple"),
    ("kid", "Kid"),
]

def get_setting(name, default):
    return getattr(settings, "FORMKIT", {}).get(name, default)

def import_from_path(path: str):
    if not isinstance(path, str):
        return path
    mod, cls = path.rsplit(".", 1)
    return getattr(import_module(mod), cls)

def admin_permission():
    perm = get_setting("ADMIN_PERMISSION", "rest_framework.permissions.IsAdminUser")
    return import_from_path(perm)

def submit_permission():
    perm = get_setting("SUBMIT_PERMISSION", "rest_framework.permissions.IsAuthenticated")
    return import_from_path(perm)

def form_types():
    return get_setting("FORM_TYPES", DEFAULT_FORM_TYPES)
