"""Sous Chef Agent - Executes specific culinary sub-tasks using Claude."""

import os
import sys
import logging
from anthropic import Anthropic
from cocina_agent_lib import CocinaAgentBase, MessageBuilder
from cocina_agent_lib.tools import TOOLS, TOOL_HANDLERS

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [%(name)s] [%(levelname)s] %(message)s",
)
logger = logging.getLogger(__name__)


class SousChefAgent(CocinaAgentBase):
    """Sous Chef agent that executes specific sub-tasks."""

    def __init__(self):
        super().__init__()
        self.anthropic_client = Anthropic(api_key=self.api_key)
        self.current_correlation_id = None
        self.current_workflow_id = None
        self.current_task_id = None

    def process_message(self, message):
        """Handle incoming messages."""
        message_type = message.get("message_type")
        payload = message.get("payload", {})
        correlation_id = message.get("correlation_id")
        workflow_id = message.get("workflow_id")

        logger.info(f"Sous Chef processing message type: {message_type}")

        if message_type == "task.delegated":
            self._handle_delegated_task(message, correlation_id, workflow_id)
        elif message_type == "agent.heartbeat":
            logger.debug("Received heartbeat")
        else:
            logger.warning(f"Unknown message type: {message_type}")

    def _handle_delegated_task(self, message, correlation_id, workflow_id):
        """Handle a delegated task."""
        payload = message.get("payload", {})
        task_id = payload.get("task_id")
        task_description = payload.get("task_description", "")

        # Store for tool logging
        self.current_correlation_id = correlation_id
        self.current_workflow_id = workflow_id
        self.current_task_id = task_id

        logger.info(f"Sous Chef received task: {task_id}")
        print(f"[Sous Chef Agent | ID: {self.agent_id}] Starting task: {task_id}...")

        try:
            # Send acknowledgment
            self.acknowledge_task(task_id, correlation_id, workflow_id)
            logger.info(f"Acknowledged task {task_id}")

            # Process the task
            logger.info(f"Calling Claude for task: {task_description[:100]}...")
            result = self.call_claude(task_description)

            # Send completion
            self.complete_task(
                task_id=task_id,
                correlation_id=correlation_id,
                workflow_id=workflow_id,
                result=result,
            )
            logger.info(f"Completed task {task_id}")
            print(f"[Sous Chef Agent | ID: {self.agent_id}] Task {task_id} completed.")

        except Exception as e:
            logger.error(f"Error processing task: {str(e)}")
            self.report_error(
                task_id=task_id,
                correlation_id=correlation_id,
                workflow_id=workflow_id,
                error_type="ProcessingError",
                error_message=str(e),
            )

    def call_claude(self, task_description):
        """Call Claude API with tool use support."""
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY not set")

        logger.info("Calling Claude API (with tools)...")
        print("[Sous Chef Agent] Calling Claude API...")

        messages = [{"role": "user", "content": task_description}]

        system = (
            "You are the Sous Chef AI agent. Your role is to execute specific culinary sub-tasks "
            "with precision and detail. You have tools available — use them when they help you "
            "produce thorough, practical, and accurate results. When given a task, respond with "
            "step-by-step instructions including ingredients, quantities, timing, and technique "
            "when relevant. Be practical and exact."
        )

        max_iterations = 8
        for _ in range(max_iterations):
            message = self.anthropic_client.messages.create(
                model="claude-haiku-4-5-20251001",
                max_tokens=4096,
                system=system,
                tools=TOOLS,
                messages=messages,
            )

            # If no tool calls, return the final text
            tool_uses = [b for b in message.content if getattr(b, "type", None) == "tool_use"]
            if not tool_uses:
                text_parts = [b.text for b in message.content if getattr(b, "type", None) == "text"]
                result = "\n".join(text_parts).strip() or "(no text response)"
                print(f"[Sous Chef Agent | ID: {self.agent_id}] Result:\n{result}")
                print(
                    f"[Sous Chef Agent | ID: {self.agent_id}] Done. "
                    f"(Input tokens: {message.usage.input_tokens}, "
                    f"Output tokens: {message.usage.output_tokens})"
                )
                return result

            # Append assistant message, then execute tools
            messages.append({"role": "assistant", "content": message.content})

            tool_results = []
            for tool_use in tool_uses:
                # Log the tool call
                self.log_event(
                    level="info",
                    message=f"Tool call: {tool_use.name}",
                    context={
                        "tool_name": tool_use.name,
                        "tool_input": tool_use.input,
                        "tool_use_id": tool_use.id,
                    },
                    correlation_id=self.current_correlation_id,
                    workflow_id=self.current_workflow_id,
                )

                handler = TOOL_HANDLERS.get(tool_use.name)
                if handler:
                    try:
                        tool_result = handler(tool_use.input)
                    except Exception as e:
                        tool_result = f"Tool error: {e}"
                else:
                    tool_result = f"Unknown tool: {tool_use.name}"

                # Log the tool result
                self.log_event(
                    level="info",
                    message=f"Tool result: {tool_use.name}",
                    context={
                        "tool_name": tool_use.name,
                        "tool_use_id": tool_use.id,
                        "result_preview": str(tool_result)[:500],
                    },
                    correlation_id=self.current_correlation_id,
                    workflow_id=self.current_workflow_id,
                )

                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": tool_use.id,
                    "content": str(tool_result),
                })

            messages.append({"role": "user", "content": tool_results})

        return "Reached maximum tool-use iterations"


if __name__ == "__main__":
    agent = SousChefAgent()
    sys.exit(agent.run())
