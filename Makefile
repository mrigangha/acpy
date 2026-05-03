

run_engine:
	celery -A tasks worker --pool=threads --concurrency=4 --loglevel=info
