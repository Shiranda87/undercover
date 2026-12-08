"""A stub model, so that no test calls a real one."""

from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatResult


class StubModel(GenericFakeChatModel):
    """A chat model that gives scripted replies in place of a real model."""

    prompts: list[str] = []

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.prompts.append(messages[0].text)
        return super()._generate(messages, stop, run_manager, **kwargs)


def stub(*replies: AIMessage) -> StubModel:
    """Return a stub model that gives these replies in turn."""
    return StubModel(messages=iter(replies))


def calls(*tool_calls: tuple[str, dict[str, Any]]) -> AIMessage:
    """Return a model reply that calls these tools."""
    return AIMessage(
        content="",
        tool_calls=[
            {"name": name, "args": args, "id": f"call-{name}"}
            for name, args in tool_calls
        ],
    )
