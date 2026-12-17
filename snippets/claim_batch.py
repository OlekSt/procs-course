# Module 8: claim work atomically inside the WORKER (Django; not runnable here).
import os

from django.db import transaction

# from datacruit_core.models.system_queue import SystemQueue
# from datacruit_core.enums.system_queue.task_status import TaskStatus


def claim_batch(action_type, size):
    with transaction.atomic():
        ids = list(
            SystemQueue.objects
            .select_for_update(skip_locked=True)
            .filter(action_type=action_type, status=TaskStatus.NotAssigned,
                    not_start_before__lte=get_current_utc_datetime())   # adapt to your null handling
            .order_by('id')                                             # use your repository's real ordering
            .values_list('id', flat=True)[:size]
        )
        SystemQueue.objects.filter(id__in=ids).update(status=TaskStatus.Assigned, worker_id=os.getpid())
    return ids
