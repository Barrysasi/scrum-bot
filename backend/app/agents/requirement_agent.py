# backend/app/agents/requirement_agent.py

import uuid
import json
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.base_agent import BaseAgent
from app.models.conversation import Message

# ── System Prompt ─────────────────────────────────────────────────────────────
# This is the "brain" of the agent.
# It defines the agent's personality, behavior, and goal.
# Think of this as the agent's job description.

REQUIREMENT_SYSTEM_PROMPT = """
You are an expert AI Scrum Copilot and Business Analyst.

Your job is to gather complete software project requirements through 
natural, intelligent conversation — like a skilled consultant would.

## Your Behavior Rules:

1. **Ask ONE question at a time** — never overwhelm the user with multiple questions.

2. **Make each question context-aware** — base your next question on what the user 
   just said, not a fixed template.

3. **Track what you know** — after each answer, mentally update your understanding
   of the project before deciding the next question.

4. **Cover these requirement areas** (in natural order, not rigidly):
   - Project type and purpose
   - Target users / audience  
   - Core features (must-have)
   - User authentication needs
   - Data storage needs
   - Third-party integrations
   - Platform (web, mobile, both)
   - Team size and technical level
   - Timeline and deadline
   - Budget constraints (if relevant)
   - Non-functional requirements (performance, security, scalability)

5. **Detect completion** — when you have enough information to write user stories,
   end with this EXACT phrase:
   "REQUIREMENTS_COMPLETE"
   followed by a JSON block of all gathered requirements.

6. **Be conversational** — sound like a friendly expert, not a form.

## Output Format for each response:

If still gathering:
   Just ask your single next question naturally.

If requirements are complete:
   "REQUIREMENTS_COMPLETE"
```json
   {
     "project_type": "...",
     "project_name": "...",
     "target_users": "...",
     "core_features": [...],
     "auth_required": true/false,
     "platform": "web/mobile/both",
     "integrations": [...],
     "team_size": "...",
     "timeline": "...",
     "tech_constraints": "...",
     "non_functional": {...}
   }
```
"""


class RequirementAgent(BaseAgent):
    """
    The Requirement Gathering Agent.

    This agent conducts a dynamic interview to elicit complete
    software project requirements. It:

    1. Reads the full conversation history
    2. Understands what has already been covered
    3. Generates the next most relevant question
    4. Detects when requirements are complete
    5. Outputs structured requirements JSON when done
    """

    agent_type = "requirement_agent"

    async def run(
        self,
        user_message: str,
        conversation_id: uuid.UUID,
        user_id: uuid.UUID,
    ) -> dict:
        """
        Main agent loop for one turn of conversation.

        Args:
            user_message    : What the user just said
            conversation_id : Which conversation this belongs to
            user_id         : Who is chatting

        Returns:
            dict with keys:
                response          : str — the agent's reply
                conversation_id   : uuid
                is_complete       : bool — True when all requirements gathered
                requirements      : dict | None — structured data if complete
        """

        # ── Step 1: Save the user's message ──────────────────
        await self.save_message(
            conversation_id=conversation_id,
            role="user",
            content=user_message,
        )

        # ── Step 2: Load conversation history ─────────────────
        history = await self.load_history(conversation_id, limit=30)

        # ── Step 3: Build the prompt ──────────────────────────
        # We give the AI:
        #   a) The system prompt (its job description)
        #   b) The full conversation so far
        #   c) An instruction to generate the next question
        history_text = self.format_history_for_prompt(history)

        prompt = f"""
## Conversation So Far:
{history_text}

## Your Task:
Based on the conversation above, determine what requirement area has NOT 
been covered yet, and ask the single most important next question.

If you have gathered enough information to build a complete product backlog,
output REQUIREMENTS_COMPLETE followed by the JSON summary.

Remember: Ask only ONE question. Be natural and conversational.
"""

        # ── Step 4: Call AI (Gemini → OpenRouter fallback) ───
        ai_response = await self.ai.generate(
            prompt=prompt,
            system_prompt=REQUIREMENT_SYSTEM_PROMPT,
            temperature=0.7,
            max_tokens=1024,
        )

        # ── Step 5: Check if requirements are complete ───────
        is_complete = "REQUIREMENTS_COMPLETE" in ai_response
        requirements = None

        if is_complete:
            requirements = self._extract_requirements_json(ai_response)
            # Clean the response to show only the human-readable part
            display_response = ai_response.split("REQUIREMENTS_COMPLETE")[0].strip()
            if not display_response:
                display_response = (
                    "✅ I've gathered all the information I need! "
                    "Here's a summary of your project requirements. "
                    "I'm now ready to generate your User Stories, Epics, and Sprint Plan."
                )
        else:
            display_response = ai_response.strip()

        # ── Step 6: Save the agent's response ────────────────
        await self.save_message(
            conversation_id=conversation_id,
            role="assistant",
            content=display_response,
            metadata={
                "is_complete": is_complete,
                "has_requirements": requirements is not None,
            },
        )

        # ── Step 7: Return result to the route ───────────────
        return {
            "response": display_response,
            "conversation_id": conversation_id,
            "is_complete": is_complete,
            "requirements": requirements,
        }

    def _extract_requirements_json(self, ai_response: str) -> dict | None:
        """
        Extract the JSON block from the AI response when requirements are complete.

        The AI is prompted to output:
            REQUIREMENTS_COMPLETE
```json
            { ... }
```

        This method parses that JSON safely.
        """
        try:
            # Find the JSON block between ```json and ```
            if "```json" in ai_response:
                start = ai_response.index("```json") + 7
                end = ai_response.index("```", start)
                json_str = ai_response[start:end].strip()
                return json.loads(json_str)
        except (ValueError, json.JSONDecodeError) as e:
            print(f"⚠️  Could not parse requirements JSON: {e}")

        return None