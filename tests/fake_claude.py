"""A stand-in for Claude that replies with answers we wrote ahead of time

The real library still builds and reads every message, but nothing leaves the computer
"""

import json

import anthropic
import httpx2


class FakeClaude:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.client = anthropic.Anthropic(
            api_key="fake-key",
            max_retries=0,
            http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self._answer)),
        )

    def _answer(self, request):
        self.requests.append(json.loads(request.content))
        assert self.replies, "the detective asked for more replies than the test wrote"
        reply = self.replies.pop(0)
        if isinstance(reply, int):
            error = {"type": "error", "error": {"type": "api_error", "message": "fake error"}}
            return httpx2.Response(reply, json=error)
        return httpx2.Response(200, json=reply)

    def tool_result(self, request_number=-1):
        """What the detective sent back after running a tool"""
        [result] = self.requests[request_number]["messages"][-1]["content"]
        return result


def message(content, stop_reason):
    return {
        "id": "msg_fake",
        "type": "message",
        "role": "assistant",
        "model": "claude-haiku-5-5",
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1000, "output_tokens": 200},
    }


def asks_for_sky(name="check_sky", **changes):
    """Claude asks to check the sky over Paris during the space station pass"""
    question = {
        "latitude": 48.8566,
        "longitude": 2.3522,
        "local_time": "2026-12-26 06:43",
        "timezone": "Europe/Paris",
        "margin_minutes": 15,
        **changes,
    }
    call = {"type": "tool_use", "id": "toolu_fake", "name": name, "input": question}
    return message([call], "tool_use")


def gives_verdict(**changes):
    verdict = {
        "verdict": "identified",
        "object": "ISS (ZARYA)",
        "confidence": 95,
        "summary": "It was most likely the International Space Station.",
        "evidence": ["It crossed from northwest to east in about three minutes"],
        "ruled_out": [{"object": "Venus", "reason": "Planets don't cross the sky in minutes"}],
        **changes,
    }
    return message([{"type": "text", "text": json.dumps(verdict)}], "end_turn")
