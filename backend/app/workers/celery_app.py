from celery import Celery

from app.core.config import get_settings

s = get_settings()
celery = Celery("sentriq", broker=s.redis_url, include=["app.workers.tasks"])
celery.conf.update(task_default_queue="scans", task_ignore_result=True, task_soft_time_limit=240, task_time_limit=270,
                   worker_prefetch_multiplier=1, worker_max_tasks_per_child=50, task_serializer="json",
                   accept_content=["json"], broker_connection_retry_on_startup=True,
                   beat_schedule={"monitoring": {"task": "sentriq.monitor_tick", "schedule": s.monitor_tick_seconds,
                                                 "options": {"expires": max(s.monitor_tick_seconds - 1, 1)}}},
                   broker_transport_options={"socket_connect_timeout": 3, "socket_timeout": 10})
