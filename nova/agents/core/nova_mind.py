"""
NOVA Mind core module.
Cloud-first conversational assistant and task management.
"""

import json
import os
import uuid
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from nova.memory.conversation_history import ConversationHistory
from nova.memory.user_profile import UserProfile


class TaskItem:
  def __init__(self, title: str, completed: bool = False, task_id: str = None,
               category: str = "general", priority: str = "Medium",
               due_date: Optional[str] = None):
    self.id = task_id or str(uuid.uuid4())
    self.title = title
    self.completed = completed
    self.category = category
    self.priority = priority
    self.due_date = due_date

  def to_dict(self) -> Dict[str, Any]:
    return {"id": self.id, "title": self.title, "completed": self.completed,
            "category": self.category, "priority": self.priority,
            "due_date": self.due_date}


class NovaMind:
  def __init__(self, storage_path: str = None):
    self.user_profile = UserProfile.load()
    self.conversation_history = ConversationHistory()
    self.storage_path = storage_path or os.path.expanduser("~/.nova_todo_tasks.json")
    self.tasks: List[TaskItem] = []
    self._load_tasks()

  def _load_tasks(self) -> None:
    if os.path.exists(self.storage_path):
      try:
        with open(self.storage_path, "r", encoding="utf-8") as f:
          data = json.load(f)
        self.tasks = [TaskItem(title=i.get("title", ""), completed=i.get("completed", False),
                               task_id=i.get("id"), category=i.get("category", "general"),
                               priority=i.get("priority", "Medium"), due_date=i.get("due_date"))
                      for i in data]
      except (OSError, ValueError, TypeError):
        self.tasks = []

  def _save_tasks(self) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(self.storage_path)), exist_ok=True)
    with open(self.storage_path, "w", encoding="utf-8") as f:
      json.dump([t.to_dict() for t in self.tasks], f, indent=2)

  def add_task(self, title: str, category: str = "general",
               priority: str = "Medium", due_date: Optional[str] = None) -> TaskItem:
    task = TaskItem(title=title, category=category, priority=priority, due_date=due_date)
    self.tasks.append(task)
    self._save_tasks()
    return task

  def get_all_tasks(self) -> List[TaskItem]:
    return self.tasks

  def toggle_task(self, task_id: str) -> Optional[TaskItem]:
    for task in self.tasks:
      if task.id == task_id:
        task.completed = not task.completed
        self._save_tasks()
        return task
    return None

  def delete_task(self, task_id: str) -> bool:
    initial_len = len(self.tasks)
    self.tasks = [t for t in self.tasks if t.id != task_id]
    if len(self.tasks) < initial_len:
      self._save_tasks()
      return True
    return False

  @staticmethod
  def _gateway_config():
    api_key = os.environ.get("FREELLMAPI_API_KEY", "").strip()
    base_url = os.environ.get("NOVA_API_BASE_URL", "").strip().rstrip("/")
    if not api_key or not base_url:
      return None, "Cloud AI is not configured. Set FREELLMAPI_API_KEY and NOVA_API_BASE_URL in the server's encrypted environment settings."
    parsed = urlparse(base_url)
    if parsed.scheme != "https" or not parsed.netloc or parsed.hostname in ("localhost", "127.0.0.1", "::1"):
      return None, "NOVA_API_BASE_URL must be the HTTPS API base URL supplied by your cloud model provider."
    return (api_key, base_url), None

  def _ask_cloud_model(self, user_input: str) -> str:
    config, config_error = self._gateway_config()
    if config_error:
      return config_error
    api_key, base_url = config

    system_prompt = (
      "You are NOVA, a capable conversational assistant. Be direct, practical, and accurate. "
      "Use the conversation context provided. Never claim to have executed an action unless a connected "
      "tool has actually confirmed it. Never reveal secrets. Ask for approval before destructive, "
      "irreversible, financial, or externally consequential actions. You do not have device-control "
      "tools unless they are explicitly connected to this session."
    )
    messages = [{"role": "system", "content": system_prompt}]
    # The current user turn was saved before this call. Include prior turns so
    # the model receives real conversational context rather than isolated prompts.
    history = self.conversation_history.get_recent(limit=13)
    for entry in history[:-1]:
      role = entry.get("role")
      text = entry.get("content")
      if role in ("user", "assistant") and isinstance(text, str) and text.strip():
        messages.append({"role": role, "content": text[-12000:]})
    messages.append({"role": "user", "content": user_input})

    payload = json.dumps({
      "model": os.environ.get("NOVA_GATEWAY_MODEL", "auto"),
      "messages": messages,
      "stream": False,
      "max_tokens": max(128, min(int(os.environ.get("NOVA_MAX_TOKENS", "2048")), 8192)),
      "temperature": 0.25,
    }).encode("utf-8")
    request = urllib.request.Request(
      f"{base_url}/chat/completions",
      data=payload,
      headers={"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
      method="POST",
    )
    try:
      timeout = max(5.0, min(float(os.environ.get("NOVA_GATEWAY_TIMEOUT", "60")), 120.0))
      with urllib.request.urlopen(request, timeout=timeout) as response:
        result = json.loads(response.read().decode("utf-8"))
      choices = result.get("choices") or []
      if not choices:
        return "The cloud model gateway returned no answer. Check the selected model and gateway status."
      answer = str((choices[0].get("message") or {}).get("content") or "").strip()
      return answer or "The cloud model gateway returned an empty answer."
    except urllib.error.HTTPError as exc:
      # Do not echo response bodies: providers can include sensitive diagnostics.
      return f"The cloud model gateway rejected the request (HTTP {exc.code}). Check the API key, model access, and provider status."
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
      return f"The cloud model gateway could not be reached ({type(exc).__name__}). Check the HTTPS base URL and provider availability."

  def process_query(self, user_input: str) -> Dict[str, Any]:
    user_input = user_input.strip()
    if not user_input:
      return {"response": "Enter a message to begin.", "action": "empty",
              "autonomy": self.user_profile.autonomy, "tasks_count": len(self.tasks)}

    self.conversation_history.add_entry(role="user", content=user_input)
    user_input_lower = user_input.lower()

    if user_input_lower.startswith("add todo ") or user_input_lower.startswith("add task "):
      task_title = user_input[9:].strip()
      priority = "High" if "urgent" in user_input_lower else "Medium"
      task = self.add_task(task_title, priority=priority)
      response_text = f"Added task: '{task.title}' [{task.priority} Priority] (ID: {task.id[:8]})"
      action = "add_task"
    elif user_input_lower in ["list todo", "list tasks", "show todos", "show tasks"]:
      tasks_str = "\\n".join(
          f"[{'X' if t.completed else ' '}] [{t.priority}] {t.id[:8]}: {t.title}"
          for t in self.tasks)
      response_text = tasks_str if tasks_str else "No tasks in your to-do list."
      action = "list_tasks"
    else:
      response_text = self._ask_cloud_model(user_input)
      action = "ai_query"

    self.conversation_history.add_entry(role="assistant", content=response_text,
                                        metadata={"action": action})
    return {"response": response_text, "action": action,
            "autonomy": self.user_profile.autonomy, "tasks_count": len(self.tasks)}
