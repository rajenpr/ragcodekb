"""
Model Configuration for Portkey API Integration
Defines all available models and their Portkey strings
"""

from enum import Enum
from typing import Dict


class LLMModel(str, Enum):
    """Available LLM models via Portkey"""
    CLAUDE_OPUS_4_1 = "claude-opus-4-1"
    CLAUDE_OPUS_4 = "claude-opus-4"
    CLAUDE_SONNET_4_5 = "claude-sonnet-4-5"
    CLAUDE_SONNET_4 = "claude-sonnet-4"
    CLAUDE_HAIKU_4_5 = "claude-haiku-4-5"
    CLAUDE_HAIKU_3_5 = "claude-haiku-3-5"
    GPT_4O = "gpt-4o"
    GPT_4_1 = "gpt-4.1"
    GPT_4O_MINI = "gpt-4o-mini"
    O1 = "o1"
    O3_MINI = "o3-mini"


class EmbeddingModel(str, Enum):
    """Available embedding models via Portkey"""
    TEXT_EMBED_3_LG = "text-embed-3-lg"
    TEXT_EMBED_3_SM = "text-embed-3-sm"
    TEXT_EMBED_ADA = "text-embed-ada"
    TITAN_EMBED_V2 = "titan-embed-v2"


# Portkey model string mappings
PORTKEY_LLM_STRINGS: Dict[LLMModel, str] = {
    LLMModel.CLAUDE_OPUS_4_1: "@bedrock-global/us.anthropic.claude-opus-4-1-20250805-v1:0",
    LLMModel.CLAUDE_OPUS_4: "@bedrock-global/us.anthropic.claude-opus-4-20250514-v1:0",
    LLMModel.CLAUDE_SONNET_4_5: "@bedrock-global/us.anthropic.claude-sonnet-4-5-20250929-v1:0",
    LLMModel.CLAUDE_SONNET_4: "@bedrock-global/us.anthropic.claude-sonnet-4-20250514-v1:0",
    LLMModel.CLAUDE_HAIKU_4_5: "@bedrock-global/us.anthropic.claude-haiku-4-5-20251001-v1:0",
    LLMModel.CLAUDE_HAIKU_3_5: "@bedrock-global/us.anthropic.claude-3-5-haiku-20241022-v1:0",
    LLMModel.GPT_4O: "@azure-openai-eus-global/gpt-4o-dzs",
    LLMModel.GPT_4_1: "@azure-openai-eus-global/gpt-4.1-dzs",
    LLMModel.GPT_4O_MINI: "@azure-openai-eus-global/gpt-4o-mini-dzs",
    LLMModel.O1: "@azure-openai-eus-global/o1-dzs",
    LLMModel.O3_MINI: "@azure-openai-eus-global/o3-mini-dzs",
}

PORTKEY_EMBEDDING_STRINGS: Dict[EmbeddingModel, str] = {
    EmbeddingModel.TEXT_EMBED_3_LG: "@azure-openai-eus-global/text-embedding-3-large-std",
    EmbeddingModel.TEXT_EMBED_3_SM: "@azure-openai-eus-global/text-embedding-3-small-std",
    EmbeddingModel.TEXT_EMBED_ADA: "@azure-openai-eus-global/text-embedding-ada-002",
    EmbeddingModel.TITAN_EMBED_V2: "@bedrock-global/amazon.titan-embed-text-v2",
}

# Model capabilities and costs (approximate)
MODEL_SPECS = {
    LLMModel.CLAUDE_OPUS_4_1: {
        "context_window": 200_000,
        "cost_per_1m_input": 15.0,
        "cost_per_1m_output": 75.0,
        "use_case": "Complex RCA, multi-hop reasoning"
    },
    LLMModel.CLAUDE_SONNET_4_5: {
        "context_window": 200_000,
        "cost_per_1m_input": 3.0,
        "cost_per_1m_output": 15.0,
        "use_case": "Script discovery, general queries"
    },
    LLMModel.CLAUDE_HAIKU_4_5: {
        "context_window": 200_000,
        "cost_per_1m_input": 0.8,
        "cost_per_1m_output": 4.0,
        "use_case": "Batch processing, metadata extraction"
    },
    LLMModel.GPT_4O: {
        "context_window": 128_000,
        "cost_per_1m_input": 2.5,
        "cost_per_1m_output": 10.0,
        "use_case": "Alternative for A/B testing"
    },
}

EMBEDDING_SPECS = {
    EmbeddingModel.TEXT_EMBED_3_LG: {
        "dimensions": 3072,
        "cost_per_1m_tokens": 0.13,
        "use_case": "Primary embedding for code"
    },
    EmbeddingModel.TEXT_EMBED_3_SM: {
        "dimensions": 1536,
        "cost_per_1m_tokens": 0.02,
        "use_case": "Cost-optimized alternative"
    },
    EmbeddingModel.TITAN_EMBED_V2: {
        "dimensions": 1024,
        "cost_per_1m_tokens": 0.02,
        "use_case": "AWS-native option"
    },
}


def get_portkey_string(model: LLMModel | EmbeddingModel) -> str:
    """Get Portkey API string for a given model"""
    if isinstance(model, LLMModel):
        return PORTKEY_LLM_STRINGS[model]
    elif isinstance(model, EmbeddingModel):
        return PORTKEY_EMBEDDING_STRINGS[model]
    else:
        raise ValueError(f"Unknown model type: {model}")


def select_llm_for_query(query_type: str, context_size: int) -> LLMModel:
    """
    Intelligent LLM selection based on query characteristics

    Args:
        query_type: One of 'rca', 'discovery', 'batch', 'general'
        context_size: Number of tokens in context

    Returns:
        Optimal LLM model for the task
    """
    if query_type == "rca" and context_size > 50_000:
        # Complex root cause analysis needs strongest reasoning
        return LLMModel.CLAUDE_OPUS_4_1
    elif query_type == "rca":
        # Simpler RCA can use Sonnet
        return LLMModel.CLAUDE_SONNET_4_5
    elif query_type == "discovery":
        # Script discovery optimized for speed + quality
        return LLMModel.CLAUDE_SONNET_4_5
    elif query_type == "batch":
        # Bulk processing optimized for cost
        return LLMModel.CLAUDE_HAIKU_4_5
    else:
        # Default to balanced option
        return LLMModel.CLAUDE_SONNET_4_5
