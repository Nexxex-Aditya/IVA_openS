from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Optional

class ElementType(str, Enum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"
    LIST = "list"
    TABLE = "table"
    CODE = "code"
    QUOTE = "quote"
    METADATA = "metadata"

@dataclass
class Section:
    title: str
    level: int
    content: str
    start_line: int = 0
    end_line: int = 0
    subsections: list["Section"] = field(default_factory=list)
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "level": self.level,
            "content": self.content[:500] + ("..." if len(self.content) > 500 else ""),
            "lines": f"{self.start_line}-{self.end_line}",
            "subsections": [s.to_dict() for s in self.subsections]
        }

@dataclass
class Table:
    headers: list[str]
    rows: list[list[str]]
    caption: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "headers": self.headers,
            "row_count": len(self.rows),
            "caption": self.caption,
            "sample_rows": self.rows[:3]
        }
    
    def to_dataframe(self):
        import pandas as pd
        return pd.DataFrame(self.rows, columns=self.headers)

@dataclass
class ListItem:
    content: str
    level: int = 0
    ordered: bool = False
    index: int = 0

@dataclass
class CodeBlock:
    code: str
    language: str = ""
    
@dataclass
class DocumentElement:
    element_type: ElementType
    content: Any
    line_start: int = 0
    line_end: int = 0
    metadata: dict[str, Any] = field(default_factory=dict)

@dataclass 
class DocumentStructure:
    title: str
    sections: list[Section]
    tables: list[Table]
    lists: list[list[ListItem]]
    code_blocks: list[CodeBlock]
    metadata: dict[str, Any]
    raw_text: str = ""
    
    total_words: int = 0
    total_lines: int = 0
    
    def __post_init__(self):
        if self.raw_text:
            self.total_lines = len(self.raw_text.split("\n"))
            self.total_words = len(self.raw_text.split())
    
    def to_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "sections": [s.to_dict() for s in self.sections],
            "tables": [t.to_dict() for t in self.tables],
            "list_count": len(self.lists),
            "code_block_count": len(self.code_blocks),
            "metadata": self.metadata,
            "stats": {
                "total_words": self.total_words,
                "total_lines": self.total_lines,
                "section_count": len(self.sections),
                "table_count": len(self.tables)
            }
        }
    
    def get_outline(self) -> list[dict[str, Any]]:
        outline = []
        
        def add_sections(sections: list[Section], depth: int = 0):
            for section in sections:
                outline.append({
                    "title": section.title,
                    "level": section.level,
                    "depth": depth
                })
                add_sections(section.subsections, depth + 1)
        
        add_sections(self.sections)
        return outline
    
    def find_section(self, title: str) -> Optional[Section]:
        title_lower = title.lower()
        
        def search(sections: list[Section]) -> Optional[Section]:
            for section in sections:
                if title_lower in section.title.lower():
                    return section
                found = search(section.subsections)
                if found:
                    return found
            return None
        
        return search(self.sections)
    
    def get_chunks(self, chunk_size: int = 500) -> list[dict[str, Any]]:
        chunks = []
        
        meta_text = f"Title: {self.title}\n"
        for k, v in self.metadata.items():
            if isinstance(v, str):
                meta_text += f"{k}: {v}\n"
        
        if meta_text.strip():
            chunks.append({
                "text": meta_text.strip(),
                "type": "metadata",
                "section": "metadata",
                "importance": "high"
            })
        
        def chunk_section(section: Section, path: str = ""):
            current_path = f"{path}/{section.title}" if path else section.title
            
            content = section.content
            if len(content) <= chunk_size:
                if content.strip():
                    chunks.append({
                        "text": content.strip(),
                        "type": "section",
                        "section": current_path,
                        "level": section.level,
                        "importance": "high" if section.level == 1 else "medium"
                    })
            else:
                words = content.split()
                current_chunk = []
                current_len = 0
                
                for word in words:
                    if current_len + len(word) > chunk_size and current_chunk:
                        chunks.append({
                            "text": " ".join(current_chunk),
                            "type": "section_part",
                            "section": current_path,
                            "level": section.level,
                            "importance": "medium"
                        })
                        current_chunk = []
                        current_len = 0
                    
                    current_chunk.append(word)
                    current_len += len(word) + 1
                
                if current_chunk:
                    chunks.append({
                        "text": " ".join(current_chunk),
                        "type": "section_part",
                        "section": current_path,
                        "level": section.level,
                        "importance": "medium"
                    })
            
            for sub in section.subsections:
                chunk_section(sub, current_path)
        
        for section in self.sections:
            chunk_section(section)
        
        for i, table in enumerate(self.tables):
            table_text = f"Table: {table.caption}\n" if table.caption else f"Table {i+1}\n"
            table_text += "Headers: " + " | ".join(table.headers) + "\n"
            table_text += f"({len(table.rows)} rows)"
            
            chunks.append({
                "text": table_text,
                "type": "table",
                "section": f"table_{i}",
                "importance": "high"
            })
        
        return chunks