import os
from abc import ABC, abstractmethod
import anthropic
from config import *


class LLM(ABC):
    @abstractmethod
    def chat(self, user_prompt):
        """Single-turn request. Returns (text, usage dict)."""

    @abstractmethod
    def send(self, messages, cache=True):
        """Multi-turn request. Returns (text, usage dict, assistant message)."""


class Claude(LLM):
    # No refusal fallbacks: the model must not change during the experiment.
    def __init__(self, model_id):
        if not os.getenv("ANTHROPIC_API_KEY"):
            print("Error: ANTHROPIC_API_KEY doesn't exist.")
            exit(1)
        self.client = anthropic.Anthropic()
        self.model_id = model_id

    def chat(self, user_prompt, cache=True):
        text, usage, _ = self.send([{"role": "user", "content": user_prompt}], cache=cache)
        return text, usage

    def send(self, messages, cache=True):
        """Multi-turn request. messages: user turns as str, assistant turns as the content blocks
        returned here (passed back unchanged, thinking blocks included).
        Returns (text, usage dict, assistant content blocks)."""
        request = []
        user_turns = [i for i, m in enumerate(messages) if m["role"] == "user"]
        for i, m in enumerate(messages):
            if m["role"] == "user":
                block = {"type": "text", "text": m["content"]}
                # breakpoints on the last two user turns: the newest one writes the cache,
                # the previous one is where the last request wrote it
                # (1h TTL: an iteration or a repair round can take over 5 min)
                if cache and i in user_turns[-2:]:
                    block["cache_control"] = {"type": "ephemeral", "ttl": "1h"}
                request.append({"role": "user", "content": [block]})
            else:
                request.append(m)
        with self.client.messages.stream(
            model=self.model_id,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            messages=request,
        ) as stream:
            message = stream.get_final_message()
            req_id = getattr(message, "_request_id", None) or \
                getattr(getattr(stream, "response", None), "headers", {}).get("request-id")
        text = "".join(b.text for b in message.content if b.type == "text")
        u = message.usage
        usage = {
            "model": message.model,
            "stop_reason": message.stop_reason,
            "request_id": req_id,
            "input_tokens": u.input_tokens,
            "output_tokens": u.output_tokens,
            "cache_read_tokens": u.cache_read_input_tokens or 0,
            "cache_write_tokens": u.cache_creation_input_tokens or 0,
        }
        print("  [LLM] stop_reason=%s in=%d cache_w=%d cache_r=%d out=%d"
              % (usage["stop_reason"], usage["input_tokens"], usage["cache_write_tokens"],
                 usage["cache_read_tokens"], usage["output_tokens"]))
        if message.stop_reason in ("max_tokens", "refusal"):
            print("  [LLM Warning] stop_reason=%s (incomplete answer)" % message.stop_reason)
        content = [b.to_dict() for b in message.content]
        return text, usage, {"role": "assistant", "content": content}


PROVIDERS = {"anthropic": Claude}


def make_llm(model):
    provider, model_id = MODELS[model]
    if provider not in PROVIDERS:
        print("Unsupported provider: %s" % provider)
        exit(1)
    return PROVIDERS[provider](model_id)
