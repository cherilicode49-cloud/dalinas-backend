from dalinaApp.models import AdminTracking


def serialize_value(val):
    """Convert model field values into JSON-serializable primitives."""
    if val is None:
        return None
    if hasattr(val, 'pk'):
        return val.pk
    return str(val) if not isinstance(val, (bool, int, float, str, list, dict)) else val


def snapshot_instance(instance, fields):
    """Capture a dict of field values from a model instance."""
    return {field: serialize_value(getattr(instance, field, None)) for field in fields}


def compute_changes(before, after):
    """Return a dict of {field: {'old': ..., 'new': ...}} for modified fields."""
    changes = {}
    for field, new_val in after.items():
        old_val = before.get(field)
        if old_val != new_val:
            changes[field] = {'old': old_val, 'new': new_val}
    return changes


def record_admin_action(user, action, instance, description, changes=None):
    """Create an AdminTracking record for an admin action."""
    resolved_user = user if (user and getattr(user, 'is_authenticated', False)) else None
    return AdminTracking.objects.create(
        admin_user=resolved_user,
        action=action,
        model_name=instance.__class__.__name__,
        object_id=instance.pk,
        description=description,
        changes=changes or {},
    )
