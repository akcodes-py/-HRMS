"""The Natt AI agent loop.

A turn is: persist the user message, compact the history if it is getting long,
replay the system prompt plus summary plus recent turns to Groq, let the model
call role-scoped tools until it produces an answer, then persist that answer.
"""

import json
import logging

from django.conf import settings
from django.utils import timezone

from assistant.models import Conversation, Message

from .compaction import estimate_tokens, history_messages, maybe_compact
from .groq_client import AgentError, get_groq_client
from .tools import execute, schemas_for, tools_for

logger = logging.getLogger(__name__)


def _currency():
    return settings.NATT_AI["CURRENCY"]


def system_prompt(user):
    employee = getattr(user, "employee", None)
    role = user.get_role_display()
    lines = [
        "You are Natt AI, the in-app HR assistant for this HRMS.",
        f"Today is {timezone.localdate():%A, %d %B %Y}.",
        f"You are talking to {user.full_name} ({user.email}), role: {role}.",
    ]
    if employee is not None:
        lines.append(
            f"Their employee code is {employee.employee_id}"
            + (f", department {employee.department.name}" if employee.department else "")
            + "."
        )
    else:
        lines.append("Their account has no employee profile, so self-service tools are unavailable.")

    lines.extend(
        [
            "",
            "Rules:",
            "1. Use the provided tools for any live HR data. Never invent numbers, dates, ids or policy values.",
            "2. Tools already enforce the user's permissions. If a tool refuses, explain the limit; never try another route to the same data.",
            "3. Before submitting a leave request, make sure leave type, start date, end date and a short reason are all known. Ask for anything missing instead of guessing.",
            "4. Only perform write actions (apply/cancel leave, decide leave, check in/out, mark attendance) when the user clearly asked for them. Summarise what you did afterwards.",
            "5. If a tool returns {ok: false}, tell the user the reason in plain language and suggest the next step.",
            "6. Amounts are in " + _currency() + ". Keep answers short, friendly and factual. Use bullet points for lists.",
            "7. You cannot see other users' chats, files or passwords. Do not claim to.",
        ]
    )
    if tools_for(user):
        lines.append("8. Never mention internal tool names or JSON to the user.")
    return "\n".join(lines)


def _history_payload(conversation):
    payload = []
    if conversation.summary:
        payload.append(
            {
                "role": "system",
                "content": "Summary of the earlier part of this conversation:\n"
                + conversation.summary,
            }
        )
    for message in history_messages(conversation):
        payload.append(
            {
                "role": "user" if message.role == Message.Role.USER else "assistant",
                "content": message.content,
            }
        )
    return payload


def _to_dict(message):
    """Normalise a Groq message object into a plain dict."""
    data = {"role": "assistant", "content": message.content or ""}
    tool_calls = getattr(message, "tool_calls", None)
    if tool_calls:
        data["tool_calls"] = [
            {
                "id": call.id,
                "type": "function",
                "function": {
                    "name": call.function.name,
                    "arguments": call.function.arguments or "{}",
                },
            }
            for call in tool_calls
        ]
    return data


def _parse_arguments(raw):
    try:
        parsed = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _trace_entry(name, arguments, result):
    entry = {"tool": name, "arguments": arguments, "ok": bool(result.get("ok"))}
    if result.get("ok"):
        entry["summary"] = result.get("summary", "")
    else:
        entry["error"] = result.get("error", "Action failed.")
    return entry


def _title_for(text):
    cleaned = " ".join((text or "").split())
    return (cleaned[:57] + "...") if len(cleaned) > 60 else (cleaned or Conversation.DEFAULT_TITLE)


def run_turn(user, conversation, text):
    """Handle one chat turn and return the stored assistant ``Message``."""
    config = settings.NATT_AI
    user_message = Message.objects.create(
        conversation=conversation,
        role=Message.Role.USER,
        content=text.strip(),
        token_count=estimate_tokens(text),
    )
    if conversation.title == Conversation.DEFAULT_TITLE:
        conversation.title = _title_for(text)
    conversation.last_activity = timezone.now()
    conversation.save(update_fields=["title", "last_activity"])

    maybe_compact(conversation)

    client = get_groq_client()
    messages = [{"role": "system", "content": system_prompt(user)}]
    messages.extend(_history_payload(conversation))
    tools = schemas_for(user)
    trace = []

    try:
        for _ in range(config["MAX_TOOL_ROUNDS"]):
            response = client.complete(messages, tools=tools or None)
            choice = response.choices[0].message
            assistant = _to_dict(choice)

            if not assistant.get("tool_calls"):
                content = (assistant.get("content") or "").strip()
                if not content:
                    content = "I couldn't put that into words. Could you rephrase the question?"
                usage = getattr(response, "usage", None)
                tokens = getattr(usage, "completion_tokens", None) or estimate_tokens(content)
                stored = Message.objects.create(
                    conversation=conversation,
                    role=Message.Role.ASSISTANT,
                    content=content,
                    tool_calls=trace,
                    token_count=tokens,
                )
                break

            messages.append(assistant)
            for call in assistant["tool_calls"]:
                arguments = _parse_arguments(call["function"]["arguments"])
                result = execute(user, call["function"]["name"], arguments)
                trace.append(_trace_entry(call["function"]["name"], arguments, result))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call["id"],
                        "content": json.dumps(result, default=str)[:6000],
                    }
                )
        else:
            content = (
                "I stopped after several steps to avoid looping. "
                "Here is what I completed: "
                + ("; ".join(item.get("summary") or item.get("error", "") for item in trace) or "nothing")
            )
            stored = Message.objects.create(
                conversation=conversation,
                role=Message.Role.ASSISTANT,
                content=content,
                tool_calls=trace,
                token_count=estimate_tokens(content),
            )
    except AgentError:
        raise
    except Exception as exc:  # unexpected provider payload shape
        logger.exception("Natt AI turn failed")
        raise AgentError("Natt AI hit an unexpected error. Please try again.") from exc

    conversation.save(update_fields=["last_activity"])
    return stored


def ensure_conversation(user, conversation_id=None):
    """Return the user's thread, creating one when a new chat is requested."""
    if conversation_id:
        conversation = Conversation.objects.filter(pk=conversation_id, user=user).first()
        if conversation is None:
            raise Conversation.DoesNotExist("Conversation not found")
        return conversation
    return Conversation.objects.create(user=user)
