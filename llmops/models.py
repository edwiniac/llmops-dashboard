"""Data models for LLMOps Dashboard."""

from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import Optional
import json


class Provider(Enum):
    """LLM providers."""
    OPENAI = "openai"
    ANTHROPIC = "anthropic"
    GOOGLE = "google"
    COHERE = "cohere"
    LOCAL = "local"
    OTHER = "other"


@dataclass
class Request:
    """A single LLM API request."""
    id: str
    timestamp: datetime
    provider: Provider
    model: str
    
    # Token counts
    input_tokens: int
    output_tokens: int
    total_tokens: int
    
    # Cost (in USD)
    cost: float
    
    # Metadata
    tags: list[str] = field(default_factory=list)
    latency_ms: Optional[int] = None
    success: bool = True
    error: Optional[str] = None
    
    # Request details (optional, for debugging)
    prompt_preview: Optional[str] = None  # First 100 chars
    response_preview: Optional[str] = None
    
    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "timestamp": self.timestamp.isoformat(),
            "provider": self.provider.value,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "cost": self.cost,
            "tags": self.tags,
            "latency_ms": self.latency_ms,
            "success": self.success,
            "error": self.error,
            "prompt_preview": self.prompt_preview,
            "response_preview": self.response_preview,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Request":
        return cls(
            id=data["id"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            provider=Provider(data["provider"]),
            model=data["model"],
            input_tokens=data["input_tokens"],
            output_tokens=data["output_tokens"],
            total_tokens=data["total_tokens"],
            cost=data["cost"],
            tags=data.get("tags", []),
            latency_ms=data.get("latency_ms"),
            success=data.get("success", True),
            error=data.get("error"),
            prompt_preview=data.get("prompt_preview"),
            response_preview=data.get("response_preview"),
        )


@dataclass
class DailySummary:
    """Daily aggregated statistics."""
    date: date
    provider: Provider
    model: str
    
    total_requests: int
    total_tokens: int
    total_input_tokens: int
    total_output_tokens: int
    total_cost: float
    
    avg_latency_ms: Optional[float] = None
    error_count: int = 0
    
    def to_dict(self) -> dict:
        return {
            "date": self.date.isoformat(),
            "provider": self.provider.value,
            "model": self.model,
            "total_requests": self.total_requests,
            "total_tokens": self.total_tokens,
            "total_input_tokens": self.total_input_tokens,
            "total_output_tokens": self.total_output_tokens,
            "total_cost": self.total_cost,
            "avg_latency_ms": self.avg_latency_ms,
            "error_count": self.error_count,
        }


@dataclass
class Budget:
    """Budget configuration."""
    monthly_limit: float
    alert_threshold: float = 0.8  # Alert at 80%
    hard_limit: bool = False  # If True, block requests over budget
    
    # Current state
    current_spend: float = 0.0
    period_start: Optional[date] = None
    
    def is_over_threshold(self) -> bool:
        """Check if spending is over alert threshold."""
        return self.current_spend >= (self.monthly_limit * self.alert_threshold)
    
    def is_over_limit(self) -> bool:
        """Check if spending is over limit."""
        return self.current_spend >= self.monthly_limit
    
    def remaining(self) -> float:
        """Get remaining budget."""
        return max(0, self.monthly_limit - self.current_spend)
    
    def percentage_used(self) -> float:
        """Get percentage of budget used."""
        if self.monthly_limit == 0:
            return 0
        return (self.current_spend / self.monthly_limit) * 100


# Pricing data (USD per 1K tokens)
PRICING = {
    # OpenAI
    "gpt-4o": {"input": 0.0025, "output": 0.01},
    "gpt-4o-mini": {"input": 0.00015, "output": 0.0006},
    "gpt-4-turbo": {"input": 0.01, "output": 0.03},
    "gpt-4": {"input": 0.03, "output": 0.06},
    "gpt-3.5-turbo": {"input": 0.0005, "output": 0.0015},
    "o1": {"input": 0.015, "output": 0.06},
    "o1-mini": {"input": 0.003, "output": 0.012},
    
    # Anthropic
    "claude-3-5-sonnet-20241022": {"input": 0.003, "output": 0.015},
    "claude-3-5-haiku-20241022": {"input": 0.0008, "output": 0.004},
    "claude-3-opus-20240229": {"input": 0.015, "output": 0.075},
    "claude-3-sonnet-20240229": {"input": 0.003, "output": 0.015},
    "claude-3-haiku-20240307": {"input": 0.00025, "output": 0.00125},
    
    # Google
    "gemini-1.5-pro": {"input": 0.00125, "output": 0.005},
    "gemini-1.5-flash": {"input": 0.000075, "output": 0.0003},
    "gemini-1.0-pro": {"input": 0.0005, "output": 0.0015},
    
    # Cohere
    "command-r-plus": {"input": 0.003, "output": 0.015},
    "command-r": {"input": 0.0005, "output": 0.0015},
    
    # Default for unknown models
    "default": {"input": 0.001, "output": 0.002},
}


def get_pricing(model: str) -> dict:
    """Get pricing for a model."""
    # Try exact match
    if model in PRICING:
        return PRICING[model]
    
    # Try partial match
    model_lower = model.lower()
    for key in PRICING:
        if key in model_lower or model_lower in key:
            return PRICING[key]
    
    return PRICING["default"]


def calculate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """Calculate cost for a request."""
    pricing = get_pricing(model)
    input_cost = (input_tokens / 1000) * pricing["input"]
    output_cost = (output_tokens / 1000) * pricing["output"]
    return round(input_cost + output_cost, 6)
