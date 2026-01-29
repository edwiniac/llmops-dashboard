"""Request tracking wrappers for LLM clients."""

import time
import uuid
from datetime import datetime
from functools import wraps
from typing import Any, Callable, Optional

from .models import Request, Provider, calculate_cost
from .database import Database


# Global database instance
_db: Optional[Database] = None


def get_db() -> Database:
    """Get or create database instance."""
    global _db
    if _db is None:
        _db = Database()
    return _db


def track_request(
    provider: Provider,
    model: str,
    input_tokens: int,
    output_tokens: int,
    tags: list[str] = None,
    latency_ms: int = None,
    success: bool = True,
    error: str = None,
    prompt_preview: str = None,
    response_preview: str = None,
) -> Request:
    """Manually track a request."""
    total_tokens = input_tokens + output_tokens
    cost = calculate_cost(model, input_tokens, output_tokens)
    
    request = Request(
        id=str(uuid.uuid4())[:12],
        timestamp=datetime.now(),
        provider=provider,
        model=model,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        cost=cost,
        tags=tags or [],
        latency_ms=latency_ms,
        success=success,
        error=error,
        prompt_preview=prompt_preview[:100] if prompt_preview else None,
        response_preview=response_preview[:100] if response_preview else None,
    )
    
    db = get_db()
    db.add_request(request)
    
    return request


class TrackedOpenAI:
    """Wrapper around OpenAI client that tracks requests."""
    
    def __init__(self, client, tags: list[str] = None):
        self._client = client
        self._tags = tags or []
        self.chat = TrackedChatCompletions(client.chat.completions, self._tags)
        self.completions = TrackedCompletions(client.completions, self._tags)
        self.embeddings = TrackedEmbeddings(client.embeddings, self._tags)
    
    def __getattr__(self, name):
        return getattr(self._client, name)


class TrackedChatCompletions:
    """Tracked chat completions."""
    
    def __init__(self, completions, tags: list[str]):
        self._completions = completions
        self._tags = tags
    
    def create(self, **kwargs):
        """Create a chat completion and track it."""
        start_time = time.time()
        error = None
        response = None
        
        try:
            response = self._completions.create(**kwargs)
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency_ms = int((time.time() - start_time) * 1000)
            
            # Extract usage info
            model = kwargs.get("model", "unknown")
            
            if response and hasattr(response, "usage"):
                input_tokens = response.usage.prompt_tokens
                output_tokens = response.usage.completion_tokens
            else:
                # Estimate if no usage info
                input_tokens = 0
                output_tokens = 0
            
            # Get preview of prompt
            messages = kwargs.get("messages", [])
            prompt_preview = None
            if messages:
                last_user = [m for m in messages if m.get("role") == "user"]
                if last_user:
                    prompt_preview = str(last_user[-1].get("content", ""))[:100]
            
            # Get preview of response
            response_preview = None
            if response and response.choices:
                content = response.choices[0].message.content
                if content:
                    response_preview = content[:100]
            
            track_request(
                provider=Provider.OPENAI,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                tags=self._tags,
                latency_ms=latency_ms,
                success=error is None,
                error=error,
                prompt_preview=prompt_preview,
                response_preview=response_preview,
            )
        
        return response


class TrackedCompletions:
    """Tracked legacy completions."""
    
    def __init__(self, completions, tags: list[str]):
        self._completions = completions
        self._tags = tags
    
    def create(self, **kwargs):
        start_time = time.time()
        error = None
        response = None
        
        try:
            response = self._completions.create(**kwargs)
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency_ms = int((time.time() - start_time) * 1000)
            model = kwargs.get("model", "unknown")
            
            if response and hasattr(response, "usage"):
                input_tokens = response.usage.prompt_tokens
                output_tokens = response.usage.completion_tokens
            else:
                input_tokens = 0
                output_tokens = 0
            
            track_request(
                provider=Provider.OPENAI,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                tags=self._tags,
                latency_ms=latency_ms,
                success=error is None,
                error=error,
            )
        
        return response


class TrackedEmbeddings:
    """Tracked embeddings."""
    
    def __init__(self, embeddings, tags: list[str]):
        self._embeddings = embeddings
        self._tags = tags
    
    def create(self, **kwargs):
        start_time = time.time()
        error = None
        response = None
        
        try:
            response = self._embeddings.create(**kwargs)
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency_ms = int((time.time() - start_time) * 1000)
            model = kwargs.get("model", "text-embedding-3-small")
            
            if response and hasattr(response, "usage"):
                input_tokens = response.usage.total_tokens
            else:
                input_tokens = 0
            
            track_request(
                provider=Provider.OPENAI,
                model=model,
                input_tokens=input_tokens,
                output_tokens=0,
                tags=self._tags,
                latency_ms=latency_ms,
                success=error is None,
                error=error,
            )
        
        return response


class TrackedAnthropic:
    """Wrapper around Anthropic client that tracks requests."""
    
    def __init__(self, client, tags: list[str] = None):
        self._client = client
        self._tags = tags or []
        self.messages = TrackedMessages(client.messages, self._tags)
    
    def __getattr__(self, name):
        return getattr(self._client, name)


class TrackedMessages:
    """Tracked Anthropic messages."""
    
    def __init__(self, messages, tags: list[str]):
        self._messages = messages
        self._tags = tags
    
    def create(self, **kwargs):
        start_time = time.time()
        error = None
        response = None
        
        try:
            response = self._messages.create(**kwargs)
        except Exception as e:
            error = str(e)
            raise
        finally:
            latency_ms = int((time.time() - start_time) * 1000)
            model = kwargs.get("model", "unknown")
            
            if response and hasattr(response, "usage"):
                input_tokens = response.usage.input_tokens
                output_tokens = response.usage.output_tokens
            else:
                input_tokens = 0
                output_tokens = 0
            
            # Get previews
            messages = kwargs.get("messages", [])
            prompt_preview = None
            if messages:
                last_user = [m for m in messages if m.get("role") == "user"]
                if last_user:
                    content = last_user[-1].get("content", "")
                    if isinstance(content, list):
                        content = str(content[0]) if content else ""
                    prompt_preview = str(content)[:100]
            
            response_preview = None
            if response and response.content:
                response_preview = response.content[0].text[:100] if response.content else None
            
            track_request(
                provider=Provider.ANTHROPIC,
                model=model,
                input_tokens=input_tokens,
                output_tokens=output_tokens,
                tags=self._tags,
                latency_ms=latency_ms,
                success=error is None,
                error=error,
                prompt_preview=prompt_preview,
                response_preview=response_preview,
            )
        
        return response


def track_openai(client, tags: list[str] = None):
    """Wrap an OpenAI client for tracking."""
    return TrackedOpenAI(client, tags)


def track_anthropic(client, tags: list[str] = None):
    """Wrap an Anthropic client for tracking."""
    return TrackedAnthropic(client, tags)
