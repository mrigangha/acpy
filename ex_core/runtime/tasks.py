import requests

from .celery_app import app


@app.task
def deploy(project_id):
    print(f"Deploying {project_id}")
    return "done"


@app.task
def ex(workflow):
    pass
