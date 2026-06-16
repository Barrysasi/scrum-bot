import asyncio
import logging
import os
from typing import Any

import httpx
import google.generativeai as genai

from app.config import settings

logger = logging.getLogger("scrumbot.ai")


def _has_api_key(value: str | None) -> bool:
    return bool(value and value.strip() and len(value.strip()) > 10)


class AIService:
    def __init__(self):
        self.gemini_api_key = settings.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")
        self.gemini_model = settings.gemini_model or "gemini-2.5-flash"

        self.openrouter_api_key = settings.openrouter_api_key or os.environ.get("OPENROUTER_API_KEY", "")
        self.openrouter_model = settings.openrouter_model or "mistralai/mistral-7b-instruct"
        self.openrouter_base_url = settings.openrouter_base_url or "https://openrouter.ai/api/v1"

        self.gemini_enabled = _has_api_key(self.gemini_api_key)
        self.openrouter_enabled = _has_api_key(self.openrouter_api_key)

        if self.gemini_enabled:
            try:
                logger.info("Initializing Google Gemini client...")
                genai.configure(api_key=self.gemini_api_key)
                logger.info(f"✅ Gemini configured — model: {self.gemini_model}")
            except Exception as e:
                logger.error(f"Failed to initialize Gemini client: {e}")
                self.gemini_enabled = False

        if not self.gemini_enabled and self.openrouter_enabled:
            logger.warning("Gemini unavailable. OpenRouter fallback enabled.")

        if not self.gemini_enabled and not self.openrouter_enabled:
            logger.warning("No AI provider configured. The chatbot will use fallback simulation.")

    async def summarize_standup(self, yesterday: str, today: str, blockers: str, raw_text: str = None) -> str:
        """Summarizes standup details and identifies any potential hidden bottlenecks."""
        if not self.gemini_enabled and not self.openrouter_enabled:
            return self._simulate_standup_summary(yesterday, today, blockers)

        prompt = self._build_standup_prompt(yesterday, today, blockers, raw_text)
        return await self._generate_response(
            prompt,
            system_prompt=self._build_system_prompt(mode="standup"),
            fallback_message="Standup captured. (AI Summary temporarily unavailable)",
        )

    async def generate_sprint_chat_response(self, query: str, context: dict) -> tuple[str, dict]:
        """Agentic Scrum Master flow for sprint status, blockers, and team guidance."""
        if not self.gemini_enabled and not self.openrouter_enabled:
            return self._simulate_chat_response(query, context)

        prompt = self._build_chat_prompt(query, context)
        text = await self._generate_response(
            prompt,
            system_prompt=self._build_system_prompt(mode="chat"),
            fallback_message="I'm here to support you. (AI Agent Copilot offline)",
        )
        return text, {"agent_type": "ScrumMasterAgent"}

    async def test_connection(self) -> dict:
        """Probe configured providers without changing app behavior."""
        results = {}

        if self.gemini_enabled:
            try:
                await self._call_gemini(
                    prompt="Reply with exactly: OK",
                    system_prompt="",
                    temperature=0.0,
                    max_tokens=10,
                )
                results["gemini"] = "ok"
            except Exception as exc:
                results["gemini"] = f"failed: {exc}"
        else:
            results["gemini"] = "not configured"

        if self.openrouter_enabled:
            try:
                await self._call_openrouter(
                    prompt="Reply with exactly: OK",
                    system_prompt="",
                    temperature=0.0,
                    max_tokens=10,
                )
                results["openrouter"] = "ok"
            except Exception as exc:
                results["openrouter"] = f"failed: {exc}"
        else:
            results["openrouter"] = "not configured"

        return results

    def _simulate_standup_summary(self, yesterday: str, today: str, blockers: str) -> str:
        summary_parts = [
            f"Yesterday, worked on: {yesterday or 'N/A'}.",
            f"Today planning: {today or 'N/A'}.",
        ]
        if blockers:
            summary_parts.append(f"Blockers reported: {blockers}.")
        return f"**[AI Standup Summary]** {' '.join(summary_parts)}"

    def _simulate_chat_response(self, query: str, context: dict) -> tuple[str, dict]:
        sprint_info = context.get("sprint", {})
        tasks = context.get("tasks", [])
        blockers = context.get("blockers", [])
        query_lower = query.lower()

        if "status" in query_lower or "sprint" in query_lower:
            total_pts = sum(t.get("story_points", 0) or 0 for t in tasks)
            done_pts = sum(t.get("story_points", 0) or 0 for t in tasks if t.get("status") == "done")
            return (
                f"Hi! I am your Scrum Master Agent. Currently, sprint **{sprint_info.get('name', 'Active Sprint')}** has {len(tasks)} tasks "
                f"totaling {total_pts} story points, with {done_pts} points completed.\n\n"
                f"Would you like a progress summary, risk review, or next-step plan?",
                {"agent_type": "ScrumMasterAgent", "total_tasks": len(tasks), "done_points": done_pts},
            )

        if "blocker" in query_lower or "problem" in query_lower:
            open_blockers = [b for b in blockers if b.get("status") == "open"]
            if open_blockers:
                blocker_list = "\n".join(
                    [f"- **{b.get('description')}** (Severity: {b.get('severity')})" for b in open_blockers]
                )
                return (
                    f"I detected active blockers impacting sprint flow:\n{blocker_list}\n\n"
                    f"Recommend assigning an owner and removing impediments before the next planning session.",
                    {"agent_type": "BlockerAgent", "active_blockers_count": len(open_blockers)},
                )
            return (
                "No active blockers were found for this sprint. The team can continue with the current backlog.",
                {"agent_type": "BlockerAgent"},
            )

        return (
            "I can help with sprint health, blocker resolution, standup summaries, and backlog guidance. What would you like to know?",
            {"agent_type": "ScrumMasterAgent"},
        )

    def _build_standup_prompt(self, yesterday: str, today: str, blockers: str, raw_text: str | None) -> str:
        return f"""
Analyze the following Scrum team member standup details:
Yesterday's Work: {yesterday}
Today's Plan: {today}
Blockers Reported: {blockers}
Raw Audio/Text transcript: {raw_text}

Please provide a concise, structured Scrum Master summary including:
1. Key progress made.
2. Immediate priorities for today.
3. Flagged blockers and potential risks.
4. Recommended next actions and ownership.
Keep the tone professional and agile-focused.
"""

    def _build_chat_prompt(self, query: str, context: dict) -> str:
        sprint_info = context.get("sprint", {})
        tasks = context.get("tasks", [])
        blockers = context.get("blockers", [])
        standups = context.get("standups", [])
        history = context.get("history", [])

        history_str = "\n".join([f"{m.get('role').upper()}: {m.get('content')}" for m in history[-5:]])
        tasks_str = "\n".join([
            f"- {t.get('title')} [{t.get('status')}], Priority: {t.get('priority')}, SP: {t.get('story_points')}"
            for t in tasks
        ])
        blockers_str = "\n".join([
            f"- {b.get('description')} [{b.get('status')}], Severity: {b.get('severity')}"
            for b in blockers
        ])
        standups_str = "\n".join([
            f"- Yesterday: {s.get('yesterday')}, Today: {s.get('today')}, Blockers: {s.get('blockers')}"
            for s in standups
        ])

        return f"""
You are Scrumly, a premium AI Scrum Master and agile copilot.
Sprint: {sprint_info.get('name', 'Unknown Sprint')} (Goal: {sprint_info.get('goal', 'No goal set')}, Status: {sprint_info.get('status', 'unknown')})

Backlog Tasks:
{tasks_str or '- No task metadata available -'}

Active Blockers:
{blockers_str or '- No blockers currently logged -'}

Recent Standups:
{standups_str or '- No recent standup records -'}

Recent conversation history:
{history_str or '- No prior chat history -'}

User's prompt: "{query}"

Provide an insightful, supportive response as a Scrum Master. Highlight metrics, blockers, recommended next steps, and any clarifying questions in clear markdown.
"""

    async def _build_system_prompt(self, mode: str = "chat") -> str:
        if mode == "standup":
            return (
                "You are Scrumly, an autonomous Agile Scrum Master. Analyze standup updates and provide a concise, structured summary. "
                "Focus on progress, priorities, risks, and blockers. Use clear markdown and direct next steps."
            )

        return (
            "You are Scrumly, an agentic Scrum Master AI. Act proactively, identify sprint risks, progress, and blockers, "
            "and provide next-step recommendations. Keep answers concise, structured, and action-focused. "
            "If the user has not provided enough detail, ask a clarifying question rather than guessing."
        )

    async def _generate_response(
        self,
        prompt: str,
        system_prompt: str,
        fallback_message: str,
        temperature: float = 0.85,
        max_tokens: int = 512,
    ) -> str:
        if self.gemini_enabled:
            try:
                return await self._call_gemini(prompt, system_prompt, temperature, max_tokens)
            except Exception as gemini_error:
                logger.error(f"Gemini request failed: {gemini_error}")
                if self.openrouter_enabled:
                    logger.info("Falling back to OpenRouter.")
                else:
                    return f"{fallback_message} ({gemini_error})"

        if self.openrouter_enabled:
            try:
                return await self._call_openrouter(prompt, system_prompt, temperature, max_tokens)
            except Exception as openrouter_error:
                logger.error(f"OpenRouter request failed: {openrouter_error}")
                return f"{fallback_message} ({openrouter_error})"

        raise RuntimeError("No AI provider is configured.")

    async def _call_gemini(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        model = genai.GenerativeModel(
            model_name=self.gemini_model,
            system_instruction=system_prompt or None,
        )
        generation_config = genai.GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        )

        loop = asyncio.get_running_loop()
        response = await loop.run_in_executor(
            None,
            lambda: model.generate_content(
                prompt,
                generation_config=generation_config,
            ),
        )

        if not response or not getattr(response, "text", None):
            raise ValueError("Gemini returned an empty response")

        return response.text

    async def _call_openrouter(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        headers = {
            "Authorization": f"Bearer {self.openrouter_api_key}",
            "Content-Type": "application/json",
            "X-Title": settings.app_name,
        }

        body = {
            "model": self.openrouter_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{self.openrouter_base_url}/chat/completions",
                headers=headers,
                json=body,
            )
            response.raise_for_status()
            data = response.json()

        choices = data.get("choices") or []
        if not choices:
            raise ValueError("OpenRouter returned no choices")

        content = choices[0].get("message", {}).get("content")
        if not content:
            raise ValueError("OpenRouter returned empty content")

        return content


ai_service = AIService()
