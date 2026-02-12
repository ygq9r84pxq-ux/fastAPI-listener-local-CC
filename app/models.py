from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class TaskData(BaseModel):
    """Task object from the webhook payload."""

    id: str
    projectId: str = Field(alias="projectId")
    sectionId: Optional[str] = None
    name: str
    description: Optional[str] = None
    status: str
    priority: str
    order: int = 0
    dueDate: Optional[datetime] = Field(default=None, alias="dueDate")
    customFields: Optional[dict] = Field(default=None, alias="customFields")
    createdAt: Optional[datetime] = Field(default=None, alias="createdAt")
    updatedAt: Optional[datetime] = Field(default=None, alias="updatedAt")

    model_config = {"populate_by_name": True}


class WebhookBody(BaseModel):
    """The POST body received from the task management webhook."""

    event: str
    timestamp: datetime
    task: TaskData
    projectName: str = Field(alias="projectName")
    sectionName: Optional[str] = Field(default=None, alias="sectionName")

    model_config = {"populate_by_name": True}


class WebhookResponse(BaseModel):
    """Standard response for webhook processing."""

    status: str
    task_id: Optional[str] = None
    event: Optional[str] = None
    message: Optional[str] = None
