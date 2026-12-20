"""The launcher consumes load notifications without keeping a second history."""
from queue import Queue
from unittest import TestCase

from yoncode_acp import Agent


class ReplayTest(TestCase):
    def test_skip_replay_only_and_keep_streaming_contract(self):
        agent = Agent.__new__(Agent)
        agent.events, agent.inbox = [], Queue()
        agent.request_id, agent.timeout, agent.ask = 0, 1, None
        sent = []
        agent.send = sent.append
        update = {"method": "session/update", "params": {"update": {"text": "turn"}}}
        note = {"method": "session/notice"}
        seen = []
        for number, method in enumerate(("session/load", "session/prompt"), 1):
            agent.inbox.put(note)
            for _ in range(1000):
                agent.inbox.put(update)
            agent.inbox.put({"id": 71, "method": "session/request_permission", "params": {}})
            agent.inbox.put({"id": number, "result": {"ok": True}})
            options = {"retain_updates": False} if method == "session/load" else {}
            result = agent.request(method, {}, on_update=seen.append, **options)
            self.assertTrue(result["result"]["ok"])
            self.assertEqual(len(seen), number * 1000)
            self.assertEqual(sent[-1]["result"]["outcome"]["outcome"], "cancelled")
            self.assertEqual(agent.events, [note] if number == 1 else [note] + [update] * 1000)
