from __future__ import annotations

import logging
import mimetypes
import re
from pathlib import Path
from typing import Any, Optional

from iva.ddu.structure import (
    CodeBlock,
    DocumentStructure,
    ListItem,
    Section,
    Table,
)
from iva.ddu.doc_types import detect_document_type, DocumentType

logger = logging.getLogger(__name__)

class DocumentParser:
    
    def __init__(self):
        self._pdf_available = False
        self._docx_available = False
        
        try:
            import pypdf
            self._pdf_available = True
        except ImportError:
            pass
        
        try:
            import docx
            self._docx_available = True
        except ImportError:
            pass
    
    def parse(
        self,
        content: Optional[str] = None,
        file_path: Optional[str] = None
    ) -> DocumentStructure:
        if file_path:
            path = Path(file_path)
            if not path.exists():
                raise FileNotFoundError(f"File not found: {file_path}")
            
            ext = path.suffix.lower()
            content = self._read_file(path, ext)
        
        if not content:
            raise ValueError("No content or file_path provided")
        
        if file_path:
            ext = Path(file_path).suffix.lower()
        else:
            ext = ".txt"
        
        if ext in [".md", ".markdown"]:
            return self._parse_markdown(content, file_path)
        elif ext == ".csv":
            return self._parse_csv(content, file_path)
        elif ext in [".json"]:
            return self._parse_json(content, file_path)
        elif ext in [".yaml", ".yml"]:
            return self._parse_yaml(content, file_path)
        else:
            return self._parse_text(content, file_path)
    
    def _read_file(self, path: Path, ext: str) -> str:
        if ext == ".pdf":
            return self._read_pdf(path)
        elif ext == ".docx":
            return self._read_docx(path)
        elif ext == ".csv":
            return path.read_text(encoding="utf-8", errors="ignore")
        elif ext in [".json", ".yaml", ".yml"]:
            return path.read_text(encoding="utf-8")
        else:
            return path.read_text(encoding="utf-8", errors="ignore")
    
    def _read_pdf(self, path: Path) -> str:
        if not self._pdf_available:
            raise ImportError("pypdf not installed. Install with: pip install pypdf")
        
        import pypdf
        
        reader = pypdf.PdfReader(str(path))
        text_parts = []
        
        for page in reader.pages:
            text_parts.append(page.extract_text())
        
        return "\n\n".join(text_parts)
    
    def _read_docx(self, path: Path) -> str:
        if not self._docx_available:
            raise ImportError("python-docx not installed. Install with: pip install python-docx")
        
        import docx
        
        doc = docx.Document(str(path))
        text_parts = []
        
        for para in doc.paragraphs:
            text_parts.append(para.text)
        
        return "\n".join(text_parts)
    
    def _parse_markdown(self, content: str, filename: Optional[str] = None) -> DocumentStructure:
        lines = content.split("\n")
        
        metadata = self._extract_frontmatter(content)
        
        sections = self._extract_markdown_sections(lines)
        
        tables = self._extract_markdown_tables(content)
        
        code_blocks = self._extract_markdown_code_blocks(content)
        
        lists = self._extract_markdown_lists(lines)
        
        title = metadata.get("title", "")
        if not title and sections:
            title = sections[0].title
        elif not title and filename:
            title = Path(filename).stem
        
        doc_type, confidence = detect_document_type(content, filename)
        metadata["detected_type"] = doc_type.value
        metadata["type_confidence"] = confidence
        
        return DocumentStructure(
            title=title,
            sections=sections,
            tables=tables,
            lists=lists,
            code_blocks=code_blocks,
            metadata=metadata,
            raw_text=content
        )
    
    def _extract_frontmatter(self, content: str) -> dict[str, Any]:
        metadata = {}
        
        if content.startswith("---"):
            parts = content.split("---", 2)
            if len(parts) >= 3:
                try:
                    import yaml
                    metadata = yaml.safe_load(parts[1]) or {}
                except Exception:
                    pass
        
        return metadata
    
    def _extract_markdown_sections(self, lines: list[str]) -> list[Section]:
        sections: list[Section] = []
        section_stack: list[tuple[int, Section]] = []
        current_content: list[str] = []
        current_start = 0
        
        for i, line in enumerate(lines):
            header_match = re.match(r'^(#{1,6})\s+(.+)$', line)
            
            if header_match:
                if section_stack:
                    _, prev_section = section_stack[-1]
                    prev_section.content = "\n".join(current_content).strip()
                    prev_section.end_line = i - 1
                
                level = len(header_match.group(1))
                title = header_match.group(2).strip()
                
                new_section = Section(
                    title=title,
                    level=level,
                    content="",
                    start_line=i
                )
                
                while section_stack and section_stack[-1][0] >= level:
                    section_stack.pop()
                
                if section_stack:
                    _, parent = section_stack[-1]
                    parent.subsections.append(new_section)
                else:
                    sections.append(new_section)
                
                section_stack.append((level, new_section))
                current_content = []
                current_start = i + 1
            else:
                current_content.append(line)
        
        if section_stack:
            _, last_section = section_stack[-1]
            last_section.content = "\n".join(current_content).strip()
            last_section.end_line = len(lines) - 1
        
        return sections
    
    def _extract_markdown_tables(self, content: str) -> list[Table]:
        tables = []
        
        table_pattern = r'\|(.+)\|\n\|[-:\s|]+\|\n((?:\|.+\|\n)+)'
        
        for match in re.finditer(table_pattern, content):
            header_line = match.group(1)
            body_lines = match.group(2).strip().split("\n")
            
            headers = [cell.strip() for cell in header_line.split("|") if cell.strip()]
            rows = []
            
            for row_line in body_lines:
                cells = [cell.strip() for cell in row_line.split("|") if cell.strip()]
                if cells:
                    rows.append(cells)
            
            tables.append(Table(headers=headers, rows=rows))
        
        return tables
    
    def _extract_markdown_code_blocks(self, content: str) -> list[CodeBlock]:
        blocks = []
        
        pattern = r'```(\w*)\n([\s\S]*?)```'
        
        for match in re.finditer(pattern, content):
            language = match.group(1)
            code = match.group(2).strip()
            blocks.append(CodeBlock(code=code, language=language))
        
        return blocks
    
    def _extract_markdown_lists(self, lines: list[str]) -> list[list[ListItem]]:
        all_lists = []
        current_list: list[ListItem] = []
        in_list = False
        
        for line in lines:
            unordered = re.match(r'^(\s*)[-*+]\s+(.+)$', line)
            ordered = re.match(r'^(\s*)(\d+)\.\s+(.+)$', line)
            
            if unordered:
                if not in_list:
                    in_list = True
                    current_list = []
                
                indent = len(unordered.group(1))
                level = indent // 2
                current_list.append(ListItem(
                    content=unordered.group(2),
                    level=level,
                    ordered=False
                ))
            elif ordered:
                if not in_list:
                    in_list = True
                    current_list = []
                
                indent = len(ordered.group(1))
                level = indent // 2
                current_list.append(ListItem(
                    content=ordered.group(3),
                    level=level,
                    ordered=True,
                    index=int(ordered.group(2))
                ))
            elif in_list and line.strip() == "":
                if current_list:
                    all_lists.append(current_list)
                current_list = []
                in_list = False
        
        if current_list:
            all_lists.append(current_list)
        
        return all_lists
    
    def _parse_csv(self, content: str, filename: Optional[str] = None) -> DocumentStructure:
        import csv
        from io import StringIO
        
        reader = csv.reader(StringIO(content))
        rows = list(reader)
        
        if not rows:
            return DocumentStructure(
                title=Path(filename).stem if filename else "CSV",
                sections=[],
                tables=[],
                lists=[],
                code_blocks=[],
                metadata={"type": "csv"},
                raw_text=content
            )
        
        headers = rows[0]
        data_rows = rows[1:]
        
        table = Table(headers=headers, rows=data_rows)
        
        return DocumentStructure(
            title=Path(filename).stem if filename else "CSV Data",
            sections=[Section(
                title="Data",
                level=1,
                content=f"CSV with {len(data_rows)} rows and {len(headers)} columns"
            )],
            tables=[table],
            lists=[],
            code_blocks=[],
            metadata={
                "type": "csv",
                "row_count": len(data_rows),
                "column_count": len(headers),
                "columns": headers
            },
            raw_text=content
        )
    
    def _parse_json(self, content: str, filename: Optional[str] = None) -> DocumentStructure:
        import json
        
        try:
            data = json.loads(content)
        except json.JSONDecodeError as e:
            return self._parse_text(content, filename)
        
        formatted = json.dumps(data, indent=2)
        
        metadata = {"type": "json"}
        
        if isinstance(data, dict):
            metadata["keys"] = list(data.keys())
        elif isinstance(data, list):
            metadata["length"] = len(data)
        
        return DocumentStructure(
            title=Path(filename).stem if filename else "JSON",
            sections=[Section(
                title="JSON Data",
                level=1,
                content=formatted[:2000] + ("..." if len(formatted) > 2000 else "")
            )],
            tables=[],
            lists=[],
            code_blocks=[CodeBlock(code=formatted, language="json")],
            metadata=metadata,
            raw_text=content
        )
    
    def _parse_yaml(self, content: str, filename: Optional[str] = None) -> DocumentStructure:
        try:
            import yaml
            data = yaml.safe_load(content)
        except Exception:
            return self._parse_text(content, filename)
        
        metadata = {"type": "yaml"}
        
        if isinstance(data, dict):
            metadata["keys"] = list(data.keys())
        
        return DocumentStructure(
            title=Path(filename).stem if filename else "YAML",
            sections=[Section(
                title="YAML Configuration",
                level=1,
                content=content[:2000] + ("..." if len(content) > 2000 else "")
            )],
            tables=[],
            lists=[],
            code_blocks=[CodeBlock(code=content, language="yaml")],
            metadata=metadata,
            raw_text=content
        )
    
    def _parse_text(self, content: str, filename: Optional[str] = None) -> DocumentStructure:
        lines = content.split("\n")
        
        title = ""
        for line in lines[:10]:
            if line.strip():
                title = line.strip()[:100]
                break
        
        if not title and filename:
            title = Path(filename).stem
        
        doc_type, confidence = detect_document_type(content, filename)
        
        return DocumentStructure(
            title=title,
            sections=[Section(
                title="Content",
                level=1,
                content=content
            )],
            tables=[],
            lists=[],
            code_blocks=[],
            metadata={
                "detected_type": doc_type.value,
                "type_confidence": confidence
            },
            raw_text=content
        )