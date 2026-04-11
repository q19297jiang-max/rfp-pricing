"""LLM client wrapper for OpenAI-compatible APIs (e.g., omlx)."""
import json
import logging
from typing import Dict, Any, Optional, List
import httpx
from app.config.ai_config import ai_settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Wrapper for LLM API client using OpenAI-compatible endpoint."""

    def __init__(self):
        self.base_url = ai_settings.base_url
        self.model = ai_settings.model
        self.api_key = ai_settings.api_key
        self.timeout = ai_settings.request_timeout

    async def generate(
        self,
        prompt: str,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        response_format: Optional[str] = None,  # "json" for JSON output
    ) -> str:
        """Generate text from LLM.

        Args:
            prompt: The input prompt
            temperature: Sampling temperature (0-1)
            max_tokens: Maximum tokens to generate
            response_format: Response format ("json" for JSON mode)

        Returns:
            Generated text response
        """
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature or ai_settings.temperature,
            "max_tokens": max_tokens or ai_settings.max_tokens,
        }

        # Add response format for JSON mode if supported
        if response_format == "json":
            payload["response_format"] = {"type": "json_object"}

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
        except httpx.TimeoutException:
            logger.error(f"LLM request timed out after {self.timeout}s")
            raise Exception(f"Request timed out after {self.timeout}s")
        except httpx.HTTPError as e:
            logger.error(f"LLM request failed: {e}")
            raise Exception(f"Request failed: {e}")

    async def generate_json(
        self,
        prompt: str,
        schema: Optional[Dict[str, Any]] = None,
        temperature: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Generate JSON output from LLM.

        Args:
            prompt: The input prompt
            schema: JSON schema for validation (embedded in prompt)
            temperature: Sampling temperature

        Returns:
            Parsed JSON dictionary
        """
        # Add JSON formatting instructions to prompt
        formatted_prompt = f"""{prompt}

IMPORTANT: Respond ONLY with valid JSON. Do not include any explanatory text before or after the JSON.
"""
        response_text = await self.generate(formatted_prompt, temperature=temperature, response_format="json")

        try:
            return json.loads(response_text)
        except json.JSONDecodeError:
            # Fallback: try to extract JSON from response
            import re
            json_match = re.search(r'\{.*\}', response_text, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(0))
                except json.JSONDecodeError:
                    pass
            logger.error(f"Failed to parse JSON from response: {response_text[:500]}")
            raise ValueError(f"Failed to parse JSON from response")

    async def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
    ) -> str:
        """Chat completion with message history.

        Args:
            messages: List of {"role": "user|assistant", "content": "..."}
            temperature: Sampling temperature

        Returns:
            Assistant's response
        """
        url = f"{self.base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature or ai_settings.temperature,
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(url, json=payload, headers=headers)
                response.raise_for_status()
                data = response.json()
                return data["choices"][0]["message"]["content"]
        except Exception as e:
            logger.error(f"LLM chat failed: {e}")
            raise Exception(f"Chat failed: {e}")

    async def health_check(self) -> bool:
        """Check if LLM service is healthy."""
        try:
            url = f"{self.base_url}/models"
            headers = {"Authorization": f"Bearer {self.api_key}"}

            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url, headers=headers)
                return response.status_code == 200
        except Exception as e:
            logger.warning(f"LLM health check failed: {e}")
            return False

    async def list_models(self) -> List[str]:
        """List available models."""
        try:
            url = f"{self.base_url}/models"
            headers = {"Authorization": f"Bearer {self.api_key}"}
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.get(url, headers=headers)
                response.raise_for_status()
                data = response.json()
                return [m["id"] for m in data.get("data", [])]
        except Exception as e:
            logger.warning(f"Failed to list models: {e}")
            return []


# Singleton instance
llm_client = LLMClient()
