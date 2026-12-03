"""
Unit tests for NOVA core modules and cloud-only model configuration.
"""
import os
import tempfile
import unittest
from unittest.mock import patch

from nova.memory.user_profile import UserProfile
from nova.memory.conversation_history import ConversationHistory
from nova.agents.core.nova_mind import NovaMind


class TestNovaModules(unittest.TestCase):
  def test_user_profile(self):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
      path = f.name
    try:
      profile = UserProfile(name="Alice", config_path=path)
      profile.save()
      self.assertEqual(UserProfile.load(config_path=path).name, "Alice")
    finally:
      os.remove(path)

  def test_conversation_history(self):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
      path = f.name
    try:
      history = ConversationHistory(db_path=path)
      history.add_entry("user", "Hello")
      self.assertEqual(len(history.get_recent()), 1)
    finally:
      os.remove(path)

  def test_nova_mind_todo(self):
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
      path = f.name
    try:
      mind = NovaMind(storage_path=path)
      task = mind.add_task("Buy milk", priority="High", due_date="2026-12-31")
      self.assertEqual(len(mind.get_all_tasks()), 1)
      self.assertEqual(task.title, "Buy milk")
      self.assertEqual(task.priority, "High")
      self.assertEqual(task.due_date, "2026-12-31")
      self.assertTrue(mind.toggle_task(task.id).completed)
      self.assertTrue(mind.delete_task(task.id))
      self.assertEqual(len(mind.get_all_tasks()), 0)
    finally:
      os.remove(path)

  def test_cloud_gateway_requires_https_and_key(self):
    with patch.dict(os.environ, {}, clear=True):
      config, error = NovaMind._gateway_config()
      self.assertIsNone(config)
      self.assertIn("FREELLMAPI_API_KEY", error)
    with patch.dict(os.environ, {
      "FREELLMAPI_API_KEY": "test-secret",
      "NOVA_API_BASE_URL": "http://127.0.0.1:3001/v1",
    }, clear=True):
      config, error = NovaMind._gateway_config()
      self.assertIsNone(config)
      self.assertIn("HTTPS", error)

  def test_no_local_model_fallback_when_gateway_missing(self):
    with patch.dict(os.environ, {}, clear=True):
      mind = NovaMind(storage_path="/tmp/nova-test-tasks.json")
      result = mind.process_query("Explain quantum computing")
      self.assertEqual(result["action"], "ai_query")
      self.assertIn("Cloud AI is not configured", result["response"])
      self.assertNotIn("Ollama", result["response"])


if __name__ == "__main__":
  unittest.main()
