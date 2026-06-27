"""Test doubles for the LLM seam. FakeClient mirrors QwenClient.complete and returns
canned JSON content keyed by the requested action_type (read off the system/user prompt),
or a single fixed string, or raises a configured exception."""
import json


class FakeClient:
    def __init__(self, script):
        # script: a str (always returned), an Exception (always raised),
        # or a dict[action_type, str] keyed off the task line in the user message.
        self.script = script
        self.calls = []

    async def complete(self, messages, *, temperature, model=None, response_format=None, extra_body=None):
        self.calls.append({"messages": messages, "temperature": temperature,
                           "model": model, "extra_body": extra_body})
        if isinstance(self.script, Exception):
            raise self.script
        if isinstance(self.script, str):
            return self.script
        user = messages[1]["content"]
        for action_type, payload in self.script.items():
            if action_type in user:
                return payload
        import json
        return json.dumps({"message": "(no scripted reply)"})
