"""Chat turn: persist messages, call the model, and execute allowlisted tools."""

from __future__ import annotations

import json
import logging
import uuid
from typing import Any

from app.ai.openai_responses_client import (
    OpenAIResponsesClient,
    function_calls,
    parse_call_arguments,
    response_text,
)
from app.ai.prompt_builder import PromptBuilder
from app.ai.safety_guard import SafetyGuard
from app.ai.tool_router import ToolContext, ToolRouter, tool_fail
from app.ai.tool_schemas import openai_tools
from app.api.deps import PatientContext
from app.config import settings
from app.exceptions import NotFoundError
from app.infrastructure.unit_of_work import UnitOfWork
from app.schemas.database import Conversation, MessageRole

logger = logging.getLogger(__name__)

MUTATING_TOOLS = {"book_appointment", "cancel_appointment", "reschedule_appointment"}
ALLOWED_CONFIRMATIONS = MUTATING_TOOLS


class ChatOrchestrator:
    """Runs one patient chat turn."""

    def __init__(self) -> None:
        self.safety = SafetyGuard()
        self.prompts = PromptBuilder()

    async def handle(
        self,
        patient: PatientContext,
        content: str,
        *,
        conversation_id: uuid.UUID | None = None,
        confirmed_action: dict[str, Any] | None = None,
        idempotency_key: uuid.UUID | None = None,
    ) -> dict[str, Any]:
        """Persist the user turn and return the assistant reply plus tool facts."""
        emergency = self.safety.emergency_message(content)
        self.safety.check_content_safety(content)
        conversation, history = await self._begin_turn(patient, content, conversation_id)
        await self._remember(patient.patient_id, conversation.conversation_id)

        if emergency:
            await self._save_assistant(conversation.conversation_id, emergency, None, [])
            return self._payload(conversation.conversation_id, emergency, [], None, [])

        if confirmed_action:
            result = await self._run_confirmed_action(
                confirmed_action,
                patient,
                idempotency_key,
            )
            reply = result.get("message") or "I could not complete that request."
            cards = cards_from_result(str(confirmed_action.get("tool")), result)
            transaction = transaction_from(str(confirmed_action.get("tool")), result)
            tool_calls = [{"name": confirmed_action.get("tool"), "result": result}]
            await self._save_assistant(conversation.conversation_id, reply, None, tool_calls)
            return self._payload(conversation.conversation_id, reply, cards, transaction, tool_calls)

        reply, tool_calls, response_id = await self._model_loop(history, patient, idempotency_key)
        cards: list[dict[str, Any]] = []
        transaction = None
        for call in tool_calls:
            produced = cards_from_result(call["name"], call["result"])
            cards.extend(produced)
            maybe = transaction_from(call["name"], call["result"])
            if maybe is not None:
                transaction = maybe
        if not reply:
            reply = "I could not complete that request."
        await self._save_assistant(conversation.conversation_id, reply, response_id, tool_calls)
        return self._payload(conversation.conversation_id, reply, cards, transaction, tool_calls)

    async def _model_loop(
        self,
        history: list[Any],
        patient: PatientContext,
        idempotency_key: uuid.UUID | None,
    ) -> tuple[str, list[dict[str, Any]], str | None]:
        client = OpenAIResponsesClient()
        tool_calls: list[dict[str, Any]] = []
        tools = openai_tools()
        instructions = self.prompts.SYSTEM_PROMPT
        model_input = [
            {"role": message.role.value, "content": message.content}
            for message in history
            if message.role in {MessageRole.USER, MessageRole.ASSISTANT}
        ]
        try:
            payload = await client.create_response(
                instructions=instructions,
                input_items=model_input,
                tools=tools,
            )
            rounds = 0
            max_rounds = settings.openai_max_tool_rounds
            while function_calls(payload) and rounds < max_rounds:
                outputs, recorded = await self._execute_calls(payload, patient, idempotency_key)
                tool_calls.extend(recorded)
                rounds += 1
                payload = await client.create_response(
                    instructions=instructions,
                    input_items=outputs,
                    tools=tools if rounds < max_rounds else None,
                    previous_response_id=payload.get("id"),
                )
            if function_calls(payload):
                limited = []
                for call in function_calls(payload):
                    _name, _args, call_id = parse_call_arguments(call)
                    limited.append(
                        {
                            "type": "function_call_output",
                            "call_id": call_id,
                            "output": json.dumps(
                                tool_fail("TOOL_ROUND_LIMIT", "The tool round limit was reached")
                            ),
                        }
                    )
                    tool_calls.append(
                        {
                            "name": _name or "unknown",
                            "result": tool_fail("TOOL_ROUND_LIMIT", "The tool round limit was reached"),
                        }
                    )
                payload = await client.create_response(
                    instructions=instructions,
                    input_items=limited,
                    tools=None,
                    previous_response_id=payload.get("id"),
                )
            return response_text(payload), tool_calls, payload.get("id")
        finally:
            await client.close()

    async def _execute_calls(
        self,
        payload: dict[str, Any],
        patient: PatientContext,
        idempotency_key: uuid.UUID | None,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        outputs = []
        recorded = []
        for call in function_calls(payload):
            name, arguments, call_id = parse_call_arguments(call)
            result = await self._execute_tool(name, arguments, patient, idempotency_key)
            recorded.append({"name": name, "result": result})
            outputs.append(
                {
                    "type": "function_call_output",
                    "call_id": call_id,
                    "output": json.dumps(result),
                }
            )
        return outputs, recorded

    async def _execute_tool(
        self,
        name: str,
        arguments: Any,
        patient: PatientContext,
        idempotency_key: uuid.UUID | None,
    ) -> dict[str, Any]:
        ctx = ToolContext(
            patient_id=patient.patient_id,
            identity_subject=patient.identity_subject,
            idempotency_key=idempotency_key if name == "book_appointment" else None,
        )
        uow = UnitOfWork()
        try:
            await uow.begin()
            result = await ToolRouter(uow, timeout_seconds=settings.openai_timeout_seconds).execute(
                name,
                arguments,
                ctx,
            )
            if result.get("ok"):
                await uow.commit()
            else:
                await uow.rollback()
            return result
        except Exception:
            await uow.rollback()
            logger.exception("Tool execution failed")
            return tool_fail("TOOL_ERROR", "The tool could not complete")
        finally:
            await uow.session.close()

    async def _run_confirmed_action(
        self,
        action: dict[str, Any],
        patient: PatientContext,
        idempotency_key: uuid.UUID | None,
    ) -> dict[str, Any]:
        name = str(action.get("tool") or "")
        if name not in ALLOWED_CONFIRMATIONS:
            return tool_fail("TOOL_NOT_ALLOWED", "That confirmation is not allowed")
        arguments = dict(action.get("arguments") or {})
        arguments["confirmation"] = True
        return await self._execute_tool(name, arguments, patient, idempotency_key)

    async def _begin_turn(
        self,
        patient: PatientContext,
        content: str,
        conversation_id: uuid.UUID | None,
    ) -> tuple[Conversation, list[Any]]:
        uow = UnitOfWork()
        try:
            await uow.begin()
            if conversation_id is not None:
                conversation = await uow.conversations.find_for_patient(
                    conversation_id,
                    patient.patient_id,
                )
                if conversation is None:
                    raise NotFoundError("Conversation not found")
            else:
                conversation = await uow.conversations.find_active_by_patient(patient.patient_id)
                if conversation is None:
                    conversation = Conversation(
                        conversation_id=uuid.uuid4(),
                        patient_id=patient.patient_id,
                        status="active",
                    )
                    uow.conversations.session.add(conversation)
                    await uow.conversations.session.flush()
            await uow.messages.add_message(
                conversation_id=conversation.conversation_id,
                role=MessageRole.USER,
                content=content,
            )
            history = await uow.messages.find_recent(conversation.conversation_id, limit=10)
            await uow.commit()
            return conversation, history
        except Exception:
            await uow.rollback()
            raise
        finally:
            await uow.session.close()

    async def _save_assistant(
        self,
        conversation_id: uuid.UUID,
        reply: str,
        provider_response_id: str | None,
        tool_calls: list[dict[str, Any]],
    ) -> None:
        uow = UnitOfWork()
        try:
            await uow.begin()
            for call in tool_calls:
                await uow.messages.add_message(
                    conversation_id=conversation_id,
                    role=MessageRole.TOOL,
                    content=json.dumps({"name": call["name"], "result": call["result"]}),
                )
            await uow.messages.add_message(
                conversation_id=conversation_id,
                role=MessageRole.ASSISTANT,
                content=reply,
                provider_response_id=provider_response_id,
            )
            await uow.commit()
        except Exception:
            await uow.rollback()
            raise
        finally:
            await uow.session.close()

    async def _remember(self, patient_id: int, conversation_id: uuid.UUID) -> None:
        try:
            from app.infrastructure import redis_client

            await redis_client.set(
                f"patient:{patient_id}:active_conversation",
                str(conversation_id),
                ex=60 * 60 * 12,
            )
        except Exception:
            logger.warning("Could not store the active conversation in Redis", exc_info=True)

    def _payload(
        self,
        conversation_id: uuid.UUID,
        reply: str,
        cards: list[dict[str, Any]],
        transaction: dict[str, Any] | None,
        tool_calls: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return {
            "conversation_id": str(conversation_id),
            "reply": reply,
            "cards": cards,
            "transaction": transaction,
            "tool_calls": tool_calls,
        }


def cards_from_result(name: str, result: dict[str, Any]) -> list[dict[str, Any]]:
    """Copy display cards from a tool result."""
    data = result.get("data") or {}
    if name == "search_doctors" and result.get("ok"):
        return [{"type": "doctor", **doctor} for doctor in data.get("doctors", [])]
    if name == "check_availability" and result.get("ok"):
        cards = []
        for slot in data.get("slots", []):
            cards.append(
                {
                    "type": "slot",
                    "doctor_name": data.get("doctor_name"),
                    **slot,
                    "confirmed_action": {
                        "tool": "book_appointment",
                        "arguments": {
                            "doctor_id": slot["doctor_id"],
                            "slot_id": slot["slot_id"],
                            "confirmation": True,
                        },
                    },
                }
            )
        return cards
    if result.get("code") == "CONFIRMATION_REQUIRED" and data.get("confirmed_action"):
        return [
            {
                "type": "preview",
                "preview": data.get("preview"),
                "confirmed_action": data.get("confirmed_action"),
            }
        ]
    if name == "recommend_specialty" and result.get("ok"):
        return [{"type": "specialty", **data, "message": result.get("message")}]
    return []


def transaction_from(name: str, result: dict[str, Any]) -> dict[str, Any] | None:
    """Return the database outcome for a committed mutation."""
    if name not in MUTATING_TOOLS or not result.get("ok"):
        return None
    data = result.get("data") or {}
    if "reference" not in data or "status" not in data:
        return None
    return {
        "tool": name,
        "reference": data["reference"],
        "status": data["status"],
        "appointment_id": data.get("appointment_id"),
        "slot_id": data.get("slot_id"),
        "start_at": data.get("start_at"),
    }
