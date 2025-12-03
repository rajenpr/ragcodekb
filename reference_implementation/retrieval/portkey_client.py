"""
Portkey API Client for LLM and Embedding Operations
Handles all interactions with Claude and OpenAI models via Portkey
"""

import os
from typing import List, Optional, Dict, Any
from portkey_ai import Portkey
import sys
sys.path.append('..')
from config.models import (
    LLMModel,
    EmbeddingModel,
    get_portkey_string,
    select_llm_for_query,
    EMBEDDING_SPECS
)


class PortkeyClient:
    """
    Wrapper around Portkey API for RAG operations
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        default_embedding_model: EmbeddingModel = EmbeddingModel.TEXT_EMBED_3_LG,
        default_llm_model: LLMModel = LLMModel.CLAUDE_SONNET_4_5
    ):
        """
        Initialize Portkey client

        Args:
            api_key: Portkey API key (or set PORTKEY_API_KEY env var)
            default_embedding_model: Default embedding model to use
            default_llm_model: Default LLM model to use
        """
        self.api_key = api_key or os.getenv("PORTKEY_API_KEY")
        if not self.api_key:
            raise ValueError("PORTKEY_API_KEY must be provided or set in environment")

        self.client = Portkey(api_key=self.api_key)
        self.default_embedding_model = default_embedding_model
        self.default_llm_model = default_llm_model

    def embed_text(
        self,
        text: str,
        model: Optional[EmbeddingModel] = None
    ) -> List[float]:
        """
        Generate embeddings for text using specified model

        Args:
            text: Text to embed
            model: Embedding model (defaults to TEXT_EMBED_3_LG)

        Returns:
            List of floats representing the embedding vector
        """
        model = model or self.default_embedding_model
        portkey_string = get_portkey_string(model)

        try:
            response = self.client.embeddings.create(
                model=portkey_string,
                input=text
            )
            return response.data[0].embedding
        except Exception as e:
            print(f"Error generating embedding: {e}")
            raise

    def embed_batch(
        self,
        texts: List[str],
        model: Optional[EmbeddingModel] = None,
        batch_size: int = 100
    ) -> List[List[float]]:
        """
        Generate embeddings for multiple texts in batches

        Args:
            texts: List of texts to embed
            model: Embedding model to use
            batch_size: Number of texts to embed per API call

        Returns:
            List of embedding vectors
        """
        model = model or self.default_embedding_model
        portkey_string = get_portkey_string(model)
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            try:
                response = self.client.embeddings.create(
                    model=portkey_string,
                    input=batch
                )
                batch_embeddings = [data.embedding for data in response.data]
                all_embeddings.extend(batch_embeddings)
                print(f"Embedded batch {i // batch_size + 1}/{(len(texts) + batch_size - 1) // batch_size}")
            except Exception as e:
                print(f"Error in batch {i // batch_size + 1}: {e}")
                # Add empty embeddings for failed batch
                all_embeddings.extend([[] for _ in batch])

        return all_embeddings

    def query_llm(
        self,
        prompt: str,
        model: Optional[LLMModel] = None,
        system_prompt: Optional[str] = None,
        max_tokens: int = 4000,
        temperature: float = 0.0,
        **kwargs
    ) -> str:
        """
        Query LLM with a prompt

        Args:
            prompt: User prompt
            model: LLM model to use
            system_prompt: Optional system prompt
            max_tokens: Maximum tokens to generate
            temperature: Sampling temperature (0 = deterministic)
            **kwargs: Additional parameters for the API

        Returns:
            LLM response text
        """
        model = model or self.default_llm_model
        portkey_string = get_portkey_string(model)

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        try:
            response = self.client.chat.completions.create(
                model=portkey_string,
                messages=messages,
                max_tokens=max_tokens,
                temperature=temperature,
                **kwargs
            )
            return response.choices[0].message.content
        except Exception as e:
            print(f"Error querying LLM: {e}")
            raise

    def query_with_context(
        self,
        query: str,
        context_chunks: List[Dict[str, Any]],
        query_type: str = "general",
        max_tokens: int = 4000
    ) -> str:
        """
        Query LLM with retrieved context from RAG pipeline

        Args:
            query: User's original query
            context_chunks: Retrieved chunks from vector DB
            query_type: Type of query ('rca', 'discovery', 'batch', 'general')
            max_tokens: Maximum tokens to generate

        Returns:
            LLM response
        """
        # Select optimal model based on query type and context size
        context_text = self._format_context(context_chunks)
        context_tokens = len(context_text) // 4  # Rough estimate
        model = select_llm_for_query(query_type, context_tokens)

        # Build RAG prompt
        system_prompt = self._get_system_prompt(query_type)
        user_prompt = self._build_rag_prompt(query, context_chunks)

        return self.query_llm(
            prompt=user_prompt,
            model=model,
            system_prompt=system_prompt,
            max_tokens=max_tokens
        )

    def _get_system_prompt(self, query_type: str) -> str:
        """Get appropriate system prompt for query type"""
        prompts = {
            "discovery": """You are an expert DevOps engineer analyzing legacy codebases.
Your task is to help users discover the right scripts for their use cases.
Provide clear, concise recommendations with file paths and brief descriptions.""",

            "rca": """You are an expert in root cause analysis for legacy systems.
Analyze the provided code and execution traces to identify the root cause of issues.
Focus on:
1. Dependency chains and execution flow
2. Recent changes that might have introduced bugs
3. Environment variables and configuration issues
4. Inter-script communication problems

Provide a structured analysis with clear evidence.""",

            "batch": """You are a code analysis assistant. Provide concise summaries
of the provided code chunks, focusing on key functionality and dependencies.""",

            "general": """You are an expert DevOps engineer helping users understand
and work with legacy codebases in Python, Perl, and Bash."""
        }
        return prompts.get(query_type, prompts["general"])

    def _build_rag_prompt(self, query: str, context_chunks: List[Dict[str, Any]]) -> str:
        """Build the RAG prompt with context"""
        context_text = self._format_context(context_chunks)

        prompt = f"""Based on the following code snippets from the codebase, answer this query:

**Query:** {query}

**Relevant Code Snippets:**

{context_text}

**Instructions:**
- Reference specific file paths and line numbers when relevant
- If the answer requires tracing dependencies, explain the execution flow
- If information is insufficient, clearly state what's missing
- Provide actionable recommendations when appropriate

**Answer:**"""

        return prompt

    def _format_context(self, context_chunks: List[Dict[str, Any]]) -> str:
        """Format context chunks for LLM prompt"""
        formatted = []
        for i, chunk in enumerate(context_chunks, 1):
            metadata = chunk.get("metadata", {})
            content = chunk.get("content", "")

            formatted.append(f"""
---
**Snippet {i}:**
- File: {metadata.get('script_path', 'Unknown')}
- Type: {chunk.get('chunk_type', 'Unknown')}
- Language: {metadata.get('script_language', 'Unknown')}
{f"- Function: {metadata.get('function_name')}" if metadata.get('function_name') else ''}

{content}
""")

        return '\n'.join(formatted)

    def estimate_cost(
        self,
        input_tokens: int,
        output_tokens: int,
        model: LLMModel
    ) -> float:
        """
        Estimate cost for an LLM query

        Args:
            input_tokens: Number of input tokens
            output_tokens: Number of output tokens
            model: LLM model used

        Returns:
            Estimated cost in USD
        """
        from config.models import MODEL_SPECS

        specs = MODEL_SPECS.get(model, {})
        cost_per_1m_input = specs.get("cost_per_1m_input", 0)
        cost_per_1m_output = specs.get("cost_per_1m_output", 0)

        input_cost = (input_tokens / 1_000_000) * cost_per_1m_input
        output_cost = (output_tokens / 1_000_000) * cost_per_1m_output

        return input_cost + output_cost


# Example usage
if __name__ == "__main__":
    # Initialize client
    client = PortkeyClient()

    # Test embedding
    text = "def process_logs(log_dir: str) -> bool:"
    embedding = client.embed_text(text)
    print(f"Embedding dimension: {len(embedding)}")

    # Test LLM query
    response = client.query_llm(
        prompt="What is the purpose of log rotation?",
        model=LLMModel.CLAUDE_SONNET_4_5
    )
    print(f"LLM Response: {response}")

    # Test RAG query
    mock_chunks = [
        {
            "chunk_type": "function",
            "content": "def rotate_logs(log_dir): ...",
            "metadata": {
                "script_path": "/opt/scripts/log_rotator.py",
                "script_language": "python",
                "function_name": "rotate_logs"
            }
        }
    ]

    rag_response = client.query_with_context(
        query="How do I rotate logs?",
        context_chunks=mock_chunks,
        query_type="discovery"
    )
    print(f"RAG Response: {rag_response}")
