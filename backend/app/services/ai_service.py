# backend/app/services/ai_service.py

# backend/app/services/ai_service.py

"""
AI Service — Unified interface for Gemini + OpenRouter.

Architecture Decision:
    We do NOT use LangChain here intentionally.
    LangChain adds abstraction on top of abstraction — hard to debug,
    hard to customize, and you don't learn what's actually happening.

    Instead we call the APIs directly:
      - Gemini  → google-generativeai SDK
      - OpenRouter → plain HTTP with httpx (no extra SDK needed)

    This means you understand every line. When something breaks, you
    know exactly where to look.
"""

import asyncio
import httpx
import google.generativeai as genai

from app.config import settings

# ── Configure Gemini SDK at module load time ──────────────────────────────────
# This runs ONCE when the module is first imported.
# After this, every call to genai.GenerativeModel() uses this key.
if settings.gemini_enabled:
    genai.configure(api_key=settings.gemini_api_key)
    print(f"✅ Gemini configured — model: {settings.gemini_model}")
else:
    print("⚠️  Gemini not configured — GEMINI_API_KEY missing in .env")


# ─────────────────────────────────────────────────────────────────────────────
class AIService:
    """
    Single class that wraps both AI providers.

    Every agent in your system calls:
        response = await ai_service.generate(prompt, system_prompt)

    This class handles:
        1. Trying Gemini first
        2. Catching any error (rate limit, network, quota)
        3. Automatically retrying with OpenRouter
        4. Raising a clear error if both fail
    """

    # ── Public Method ─────────────────────────────────────────────────────────
    async def generate(
        self,
        prompt: str,
        system_prompt: str = "",
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        """
        Generate an AI response. Tries Gemini first, falls back to OpenRouter.

        Args:
            prompt        : The full prompt to send (conversation + instruction)
            system_prompt : AI behavior instructions (agent personality/rules)
            temperature   : Creativity level. 0.0=focused, 1.0=creative, 0.7=balanced
            max_tokens    : Max length of AI response (~750 words at 1024 tokens)

        Returns:
            str: The AI's response text

        Raises:
            RuntimeError: If no AI provider is configured or both fail
        """

        # Guard: refuse to proceed if no AI is configured at all
        if not settings.any_ai_enabled:
            raise RuntimeError(
                "❌ No AI provider configured.\n"
                "Add GEMINI_API_KEY or OPENROUTER_API_KEY to your .env file."
            )

        # ── Try PRIMARY: Gemini ───────────────────────────────
        if settings.gemini_enabled:
            try:
                print(f"🤖 Calling Gemini ({settings.gemini_model})...")
                response = await self._call_gemini(
                    prompt, system_prompt, temperature, max_tokens
                )
                print("✅ Gemini responded successfully")
                return response

            except Exception as gemini_error:
                # Log the exact error so you can debug
                print(f"⚠️  Gemini failed: {type(gemini_error).__name__}: {gemini_error}")

                if settings.openrouter_enabled:
                    print("🔄 Switching to OpenRouter fallback...")
                else:
                    # Gemini failed and no fallback — raise immediately
                    raise RuntimeError(
                        f"Gemini failed and no fallback configured.\n"
                        f"Error: {gemini_error}"
                    )

        # ── Try FALLBACK: OpenRouter ──────────────────────────
        if settings.openrouter_enabled:
            try:
                print(f"🤖 Calling OpenRouter ({settings.openrouter_model})...")
                response = await self._call_openrouter(
                    prompt, system_prompt, temperature, max_tokens
                )
                print("✅ OpenRouter responded successfully")
                return response

            except Exception as openrouter_error:
                print(f"❌ OpenRouter also failed: {openrouter_error}")
                raise RuntimeError(
                    f"Both AI providers failed.\n"
                    f"OpenRouter error: {openrouter_error}"
                )

        raise RuntimeError("No AI provider available.")

    # ── Private: Gemini Implementation ───────────────────────────────────────
    async def _call_gemini(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        """
        Calls Google Gemini using the official SDK.

        Key concept — why run_in_executor?
        The google-generativeai SDK is SYNCHRONOUS (blocking).
        FastAPI runs on an async event loop.
        If we call a blocking function directly, it FREEZES the entire server.
        run_in_executor() runs the blocking call in a thread pool,
        so FastAPI stays responsive while waiting for Gemini.
        """

        # Build the model with system instructions
        # system_instruction tells Gemini HOW to behave (its role/personality)
        model = genai.GenerativeModel(
            model_name=settings.gemini_model,
            system_instruction=system_prompt or None,
        )

        # Configure generation parameters
        generation_config = genai.GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        )

        # Run the SYNCHRONOUS SDK call inside a thread pool
        # This prevents blocking the async event loop
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,  # None = use default ThreadPoolExecutor
            lambda: model.generate_content(
                prompt,
                generation_config=generation_config,
            )
        )

        # Extract text from the response object
        if not response.text:
            raise ValueError("Gemini returned an empty response")

        return response.text

    # ── Private: OpenRouter Implementation ───────────────────────────────────
    async def _call_openrouter(
        self,
        prompt: str,
        system_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> str:
        """
        Calls OpenRouter using plain HTTP (no SDK needed).

        OpenRouter uses the OpenAI Chat Completions format:
        POST https://openrouter.ai/api/v1/chat/completions
        {
            "model": "mistralai/mistral-7b-instruct",
            "messages": [
                {"role": "system", "content": "You are..."},
                {"role": "user",   "content": "User message"}
            ]
        }

        This is the same format as OpenAI's API — intentionally compatible.
        """

        # Build the messages array
        # System message defines the AI's behavior
        # User message is the actual prompt
        messages = []
        if system_prompt:
            messages.append({
                "role": "system",
                "content": system_prompt
            })
        messages.append({
            "role": "user",
            "content": prompt
        })

        # Headers required by OpenRouter
        headers = {
            "Authorization": f"Bearer {settings.openrouter_api_key}",
            "Content-Type": "application/json",
            # OpenRouter requires these for usage tracking
            "HTTP-Referer": "http://localhost:3000",
            "X-Title": settings.app_name,
        }

        # Request body — OpenAI-compatible format
        body = {
            "model": settings.openrouter_model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        # httpx is an async HTTP client — works natively with FastAPI
        # timeout=30.0 means: fail if no response within 30 seconds
        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(
                f"{settings.openrouter_base_url}/chat/completions",
                headers=headers,
                json=body,
            )

            # Raise an exception for HTTP errors (4xx, 5xx)
            # This triggers the fallback error handling in generate()
            response.raise_for_status()

            data = response.json()

            # OpenAI-format response structure:
            # data["choices"][0]["message"]["content"]
            content = data["choices"][0]["message"]["content"]

            if not content:
                raise ValueError("OpenRouter returned empty content")

            return content

    # ── Helper: Test Connection ───────────────────────────────────────────────
    async def test_connection(self) -> dict:
        """
        Tests both AI providers and returns their status.
        Call this from /health endpoint or a test script.

        Returns:
            {
                "gemini": "ok" | "failed: <reason>" | "not configured",
                "openrouter": "ok" | "failed: <reason>" | "not configured"
            }
        """
        results = {}

        # Test Gemini
        if settings.gemini_enabled:
            try:
                await self._call_gemini(
                    prompt="Reply with exactly: OK",
                    system_prompt="",
                    temperature=0.0,
                    max_tokens=10,
                )
                results["gemini"] = "ok"
            except Exception as e:
                results["gemini"] = f"failed: {e}"
        else:
            results["gemini"] = "not configured"

        # Test OpenRouter
        if settings.openrouter_enabled:
            try:
                await self._call_openrouter(
                    prompt="Reply with exactly: OK",
                    system_prompt="",
                    temperature=0.0,
                    max_tokens=10,
                )
                results["openrouter"] = "ok"
            except Exception as e:
                results["openrouter"] = f"failed: {e}"
        else:
            results["openrouter"] = "not configured"

        return results


# ── Module-level singleton ────────────────────────────────────────────────────
# Import this ONE instance everywhere in the app.
# Do NOT create new AIService() instances in each file.
# Singleton pattern = one shared object, consistent state.
ai_service = AIService()