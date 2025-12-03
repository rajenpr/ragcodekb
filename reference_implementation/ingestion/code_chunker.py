"""
Code Chunker for Multi-Language Legacy Codebases
Handles Python, Perl, and Bash script parsing and chunking
"""

import ast
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import List, Dict, Optional, Set
import hashlib


class Language(str, Enum):
    PYTHON = "python"
    PERL = "perl"
    BASH = "bash"
    UNKNOWN = "unknown"


@dataclass
class CodeChunk:
    """Represents a chunk of code with metadata"""
    chunk_id: str
    chunk_type: str  # "file_summary", "function", "dependency", "cross_file_call"
    content: str
    metadata: Dict
    line_range: Optional[tuple] = None

    def to_dict(self) -> dict:
        """Convert to dictionary for Qdrant payload"""
        return {
            "chunk_id": self.chunk_id,
            "chunk_type": self.chunk_type,
            "content": self.content,
            "metadata": self.metadata,
            "line_range": self.line_range
        }


class CodeChunker:
    """
    Multi-language code chunker with AST-based parsing
    """

    def __init__(self, overlap_lines: int = 5):
        self.overlap_lines = overlap_lines

    def detect_language(self, file_path: Path) -> Language:
        """Detect programming language from file extension"""
        suffix = file_path.suffix.lower()
        mapping = {
            ".py": Language.PYTHON,
            ".pl": Language.PERL,
            ".pm": Language.PERL,
            ".sh": Language.BASH,
            ".bash": Language.BASH,
        }
        return mapping.get(suffix, Language.UNKNOWN)

    def chunk_file(self, file_path: Path) -> List[CodeChunk]:
        """
        Main entry point: chunk a file based on its language

        Returns list of CodeChunk objects
        """
        language = self.detect_language(file_path)

        if language == Language.UNKNOWN:
            return []

        try:
            content = file_path.read_text(encoding='utf-8', errors='ignore')
        except Exception as e:
            print(f"Error reading {file_path}: {e}")
            return []

        if language == Language.PYTHON:
            return self._chunk_python(file_path, content)
        elif language == Language.PERL:
            return self._chunk_perl(file_path, content)
        elif language == Language.BASH:
            return self._chunk_bash(file_path, content)
        else:
            return []

    def _chunk_python(self, file_path: Path, content: str) -> List[CodeChunk]:
        """Chunk Python files using AST"""
        chunks = []
        lines = content.split('\n')

        try:
            tree = ast.parse(content)
        except SyntaxError as e:
            # Fallback for files with syntax errors
            print(f"Syntax error in {file_path}: {e}")
            return [self._create_fallback_chunk(file_path, content, Language.PYTHON)]

        # Extract file-level metadata
        imports = self._extract_python_imports(tree)
        global_vars = self._extract_python_globals(tree)
        functions = [node for node in ast.walk(tree) if isinstance(node, ast.FunctionDef)]
        classes = [node for node in ast.walk(tree) if isinstance(node, ast.ClassDef)]

        # Chunk 1: File summary
        summary_chunk = CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, "summary"),
            chunk_type="file_summary",
            content=self._create_file_summary(file_path, lines, Language.PYTHON),
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": Language.PYTHON,
                "total_functions": len(functions),
                "total_classes": len(classes),
                "imports": imports,
                "global_variables": global_vars,
                "total_lines": len(lines),
            }
        )
        chunks.append(summary_chunk)

        # Chunk 2-N: Individual functions
        for func in functions:
            func_chunk = self._create_python_function_chunk(
                file_path, func, lines, imports
            )
            chunks.append(func_chunk)

        # Chunk N+1: Classes (simplified - treat as large functions)
        for cls in classes:
            class_chunk = self._create_python_class_chunk(
                file_path, cls, lines, imports
            )
            chunks.append(class_chunk)

        return chunks

    def _extract_python_imports(self, tree: ast.AST) -> List[str]:
        """Extract all imports from Python AST"""
        imports = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    imports.append(alias.name)
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                for alias in node.names:
                    imports.append(f"{module}.{alias.name}" if module else alias.name)
        return list(set(imports))  # Deduplicate

    def _extract_python_globals(self, tree: ast.AST) -> List[str]:
        """Extract global variable names"""
        globals_list = []
        for node in tree.body:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        globals_list.append(target.id)
        return globals_list

    def _create_python_function_chunk(
        self, file_path: Path, func_node: ast.FunctionDef, lines: List[str], imports: List[str]
    ) -> CodeChunk:
        """Create a chunk for a Python function"""
        # Extract function signature
        args = [arg.arg for arg in func_node.args.args]
        signature = f"{func_node.name}({', '.join(args)})"

        # Get function body with context
        start_line = func_node.lineno - 1
        end_line = func_node.end_lineno if func_node.end_lineno else start_line + 1

        # Add overlap context
        context_start = max(0, start_line - self.overlap_lines)
        context_end = min(len(lines), end_line + self.overlap_lines)

        func_content = '\n'.join(lines[context_start:context_end])

        # Extract function calls within this function
        calls_to = self._extract_function_calls(func_node)

        # Extract docstring
        docstring = ast.get_docstring(func_node) or "No documentation"

        # Enriched content
        enriched_content = f"""
# File: {file_path}
# Function: {signature}
# Line range: {start_line + 1}-{end_line}

{docstring}

```python
{func_content}
```

Calls to: {', '.join(calls_to) if calls_to else 'None'}
"""

        return CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, f"func_{func_node.name}"),
            chunk_type="function",
            content=enriched_content,
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": Language.PYTHON,
                "function_name": func_node.name,
                "function_signature": signature,
                "line_range": [start_line + 1, end_line],
                "calls_to": calls_to,
                "imports": imports,
                "has_docstring": bool(ast.get_docstring(func_node)),
            },
            line_range=(start_line + 1, end_line)
        )

    def _extract_function_calls(self, func_node: ast.FunctionDef) -> List[str]:
        """Extract all function calls within a function"""
        calls = []
        for node in ast.walk(func_node):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name):
                    calls.append(node.func.id)
                elif isinstance(node.func, ast.Attribute):
                    calls.append(node.func.attr)
        return list(set(calls))

    def _create_python_class_chunk(
        self, file_path: Path, class_node: ast.ClassDef, lines: List[str], imports: List[str]
    ) -> CodeChunk:
        """Create chunk for Python class"""
        start_line = class_node.lineno - 1
        end_line = class_node.end_lineno if class_node.end_lineno else start_line + 1

        class_content = '\n'.join(lines[start_line:end_line])
        methods = [node.name for node in class_node.body if isinstance(node, ast.FunctionDef)]

        enriched_content = f"""
# File: {file_path}
# Class: {class_node.name}
# Methods: {', '.join(methods)}

```python
{class_content}
```
"""

        return CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, f"class_{class_node.name}"),
            chunk_type="class",
            content=enriched_content,
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": Language.PYTHON,
                "class_name": class_node.name,
                "methods": methods,
                "line_range": [start_line + 1, end_line],
            },
            line_range=(start_line + 1, end_line)
        )

    def _chunk_perl(self, file_path: Path, content: str) -> List[CodeChunk]:
        """
        Chunk Perl files using regex-based parsing
        (For production, use PPI library for proper AST parsing)
        """
        chunks = []
        lines = content.split('\n')

        # Extract subroutines using regex
        sub_pattern = re.compile(r'^\s*sub\s+(\w+)\s*\{', re.MULTILINE)
        subroutines = []

        for match in sub_pattern.finditer(content):
            sub_name = match.group(1)
            start_pos = match.start()
            # Find matching closing brace (simplified - doesn't handle nested braces perfectly)
            start_line = content[:start_pos].count('\n')
            subroutines.append((sub_name, start_line))

        # File summary chunk
        use_statements = re.findall(r'^\s*use\s+([\w:]+)', content, re.MULTILINE)
        require_statements = re.findall(r'^\s*require\s+([\w:]+|[\'"].*?[\'"])', content, re.MULTILINE)

        summary_chunk = CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, "summary"),
            chunk_type="file_summary",
            content=self._create_file_summary(file_path, lines, Language.PERL),
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": Language.PERL,
                "total_subroutines": len(subroutines),
                "use_statements": use_statements,
                "require_statements": require_statements,
                "total_lines": len(lines),
            }
        )
        chunks.append(summary_chunk)

        # Subroutine chunks
        for sub_name, start_line in subroutines:
            # Extract subroutine body (simplified)
            end_line = min(start_line + 50, len(lines))  # Assume max 50 lines
            sub_content = '\n'.join(lines[start_line:end_line])

            enriched_content = f"""
# File: {file_path}
# Subroutine: {sub_name}
# Line: {start_line + 1}

```perl
{sub_content}
```
"""

            chunks.append(CodeChunk(
                chunk_id=self._generate_chunk_id(file_path, f"sub_{sub_name}"),
                chunk_type="function",
                content=enriched_content,
                metadata={
                    "script_path": str(file_path),
                    "script_name": file_path.name,
                    "script_language": Language.PERL,
                    "function_name": sub_name,
                    "line_range": [start_line + 1, end_line],
                }
            ))

        return chunks

    def _chunk_bash(self, file_path: Path, content: str) -> List[CodeChunk]:
        """
        Chunk Bash scripts using regex-based parsing
        (For production, use bashlex library)
        """
        chunks = []
        lines = content.split('\n')

        # Extract function definitions
        func_pattern = re.compile(r'^\s*(?:function\s+)?(\w+)\s*\(\)\s*\{', re.MULTILINE)
        functions = []

        for match in func_pattern.finditer(content):
            func_name = match.group(1)
            start_line = content[:match.start()].count('\n')
            functions.append((func_name, start_line))

        # Extract sourced scripts
        source_pattern = re.compile(r'^\s*(?:source|\.)\s+([^\s;]+)', re.MULTILINE)
        sourced_scripts = [m.group(1) for m in source_pattern.finditer(content)]

        # Extract called scripts (subprocess)
        script_calls = re.findall(r'([/\w]+\.(?:sh|pl|py))', content)

        # File summary
        summary_chunk = CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, "summary"),
            chunk_type="file_summary",
            content=self._create_file_summary(file_path, lines, Language.BASH),
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": Language.BASH,
                "total_functions": len(functions),
                "sourced_scripts": sourced_scripts,
                "script_calls": list(set(script_calls)),
                "total_lines": len(lines),
            }
        )
        chunks.append(summary_chunk)

        # Function chunks
        for func_name, start_line in functions:
            end_line = min(start_line + 30, len(lines))
            func_content = '\n'.join(lines[start_line:end_line])

            enriched_content = f"""
# File: {file_path}
# Function: {func_name}
# Line: {start_line + 1}

```bash
{func_content}
```
"""

            chunks.append(CodeChunk(
                chunk_id=self._generate_chunk_id(file_path, f"func_{func_name}"),
                chunk_type="function",
                content=enriched_content,
                metadata={
                    "script_path": str(file_path),
                    "script_name": file_path.name,
                    "script_language": Language.BASH,
                    "function_name": func_name,
                    "line_range": [start_line + 1, end_line],
                }
            ))

        return chunks

    def _create_file_summary(self, file_path: Path, lines: List[str], language: Language) -> str:
        """Create a summary chunk for the entire file"""
        # Extract header comments (first 20 lines)
        header_lines = []
        for line in lines[:20]:
            stripped = line.strip()
            if stripped.startswith('#') or stripped.startswith('//'):
                header_lines.append(line)
            elif stripped and not stripped.startswith('#'):
                break

        header_comment = '\n'.join(header_lines) if header_lines else "No header documentation"

        return f"""
# File Summary: {file_path.name}
# Language: {language}
# Total Lines: {len(lines)}

{header_comment}

[This is a file-level summary chunk for semantic search]
"""

    def _create_fallback_chunk(self, file_path: Path, content: str, language: Language) -> CodeChunk:
        """Create a single chunk for files that can't be parsed"""
        lines = content.split('\n')
        preview = '\n'.join(lines[:50])  # First 50 lines

        return CodeChunk(
            chunk_id=self._generate_chunk_id(file_path, "fallback"),
            chunk_type="file_summary",
            content=f"# {file_path.name}\n\n```{language}\n{preview}\n```",
            metadata={
                "script_path": str(file_path),
                "script_name": file_path.name,
                "script_language": language,
                "parse_error": True,
                "total_lines": len(lines),
            }
        )

    def _generate_chunk_id(self, file_path: Path, suffix: str) -> str:
        """Generate deterministic chunk ID"""
        base = f"{file_path}:{suffix}"
        return hashlib.md5(base.encode()).hexdigest()


# Example usage
if __name__ == "__main__":
    chunker = CodeChunker()

    # Test with a Python file
    test_file = Path("/path/to/script.py")
    if test_file.exists():
        chunks = chunker.chunk_file(test_file)
        print(f"Generated {len(chunks)} chunks:")
        for chunk in chunks:
            print(f"  - {chunk.chunk_type}: {chunk.metadata.get('function_name', 'N/A')}")
