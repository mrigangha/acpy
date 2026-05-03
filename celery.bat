celery -A ex_core.runtime.tasks worker --pool=threads --concurrency=4 --loglevel=info
