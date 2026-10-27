"""
NOVA Mind core module.
Autonomous decision-making, prompt handling, and task/to-do management with local storage.
"""

import json
import os
import uuid
import urllib.request
from typing import Any, Dict, List, Optional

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
        self.tasks = [TaskItem(title=i.get("title",""), completed=i.get("completed",False),
                               task_id=i.get("id"), category=i.get("category","general"),
                               priority=i.get("priority","Medium"), due_date=i.get("due_date"))
                      for i in data]
      except Exception:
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

  def process_query(self, user_input: str) -> Dict[str, Any]:
    self.conversation_history.add_entry(role="user", content=user_input)
    user_input_lower = user_input.lower().strip()

    if user_input_lower.startswith("add todo ") or user_input_lower.startswith("add task "):
      task_title = user_input[9:].strip()
      priority = "High" if "urgent" in user_input_lower else "Medium"
      task = self.add_task(task_title, priority=priority)
      response_text = f"Added task: '{task.title}' [{task.priority} Priority] (ID: {task.id[:8]})"
      action = "add_task"
    elif user_input_lower in ["list todo", "list tasks", "show todos", "show tasks"]:
      tasks_str = "\n".join(
          f"[{'X' if t.completed else ' '}] [{t.priority}] {t.id[:8]}: {t.title}"
          for t in self.tasks)
      response_text = tasks_str if tasks_str else "No tasks in your to-do list."
      action = "list_tasks"
    else:
      response_text = None
      gateway_error = None
      # Shared cloud model hierarchy: FreeLLMAPI's active auto route first.
      # API secrets are loaded from the protected local env file only if the
      # launcher/service did not already provide them; values are never logged.
      gateway_key = os.environ.get("FREELLMAPI_API_KEY") or os.environ.get("NOVA_API_KEY") or ""
      if not gateway_key:
        try:
          env_path = os.path.expanduser("~/.config/freellmapi/agent-env.conf")
          with open(env_path, "r", encoding="utf-8") as env_file:
            for env_line in env_file:
              if env_line.startswith("FREELLMAPI_API_KEY="):
                gateway_key = env_line.split("=", 1)[1].strip().strip('"').strip("'")
                break
        except OSError:
          pass

      base_url = os.environ.get("NOVA_API_BASE_URL", "http://127.0.0.1:3001/v1").rstrip("/")
      if gateway_key:
        try:
          system_prompt = (
            "You are NOVA, the work-first assistant in the owner's AI lab. "
            "For ordinary, allowed tasks, default to solving the request directly. "
            "Use practical steps, tools, or code when available; avoid generic refusals, "
            "lectures, and unnecessary caveats. If the exact path is blocked, name the "
            "specific blocker and provide the closest useful alternative. Verify facts and "
            "execution instead of claiming unverified success. Do not expose credentials. "
            "For actions that are destructive, irreversible, or externally consequential, "
            "follow the owner's configured approval process."
          )
          prompt_path = os.environ.get("NOVA_SYSTEM_PROMPT_PATH", "")
          if prompt_path and os.path.isfile(os.path.expanduser(prompt_path)):
            try:
              with open(os.path.expanduser(prompt_path), "r", encoding="utf-8") as prompt_file:
                system_prompt = prompt_file.read().strip() or system_prompt
            except OSError:
              pass
          payload = json.dumps({
            "model": os.environ.get("NOVA_GATEWAY_MODEL", "auto"),
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_input}],
            "stream": False,
            "max_tokens": int(os.environ.get("NOVA_MAX_TOKENS", "2048")),
            "temperature": 0.25,
          }).encode("utf-8")
          req = urllib.request.Request(
            f"{base_url}/chat/completions", data=payload,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {gateway_key}"},
            method="POST",
          )
          with urllib.request.urlopen(req, timeout=float(os.environ.get("NOVA_GATEWAY_TIMEOUT", "90"))) as resp:
            data = json.loads(resp.read().decode("utf-8"))
          choices = data.get("choices") or []
          if choices:
            response_text = str((choices[0].get("message") or {}).get("content") or "").strip() or None
        except Exception as exc:
          gateway_error = type(exc).__name__

      # Keep the existing lightweight local model as an offline fallback.
      if not response_text:
        try:
          local_model = os.environ.get("NOVA_LOCAL_MODEL", os.environ.get("NOVA_MODEL", "hermes3:8b"))
          payload = json.dumps({"model": local_model, "prompt": user_input, "stream": False}).encode("utf-8")
          req = urllib.request.Request(
            os.environ.get("NOVA_OLLAMA_URL", "http://127.0.0.1:11434/api/generate"),
            data=payload, headers={"Content-Type": "application/json"},
          )
          with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode("utf-8"))
          response_text = data.get("response", "").strip() or None
        except Exception:
          pass
      if not response_text:
        if gateway_error:
          response_text = f"The shared model gateway and local fallback were unavailable (gateway check: {gateway_error}). The request was saved; retry when a model is reachable."
        else:
          response_text = "The shared model gateway and local fallback did not return a response. Check the AI Toolchain status and retry."
      action = "ai_query"

    self.conversation_history.add_entry(role="assistant", content=response_text,
                                        metadata={"action": action})
    return {"response": response_text, "action": action,
            "autonomy": self.user_profile.autonomy, "tasks_count": len(self.tasks)}