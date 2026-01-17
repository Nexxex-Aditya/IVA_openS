from __future__ import annotations

import json
import logging
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

import aiosqlite

from iva.config import get_config

logger = logging.getLogger(__name__)

class EpisodicMemory:
    
    def __init__(self, db_path: Optional[str] = None):
        config = get_config()
        self.db_path = db_path or config.memory.db_path
        
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        
        self._initialized = False
    
    async def _ensure_initialized(self):
        if self._initialized:
            return
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT,
                    request TEXT NOT NULL,
                    plan_reasoning TEXT,
                    skills_used TEXT,
                    success INTEGER,
                    response TEXT,
                    execution_time_ms REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                CREATE TABLE IF NOT EXISTS skill_executions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    skill_name TEXT NOT NULL,
                    inputs TEXT,
                    outputs TEXT,
                    success INTEGER,
                    error TEXT,
                    execution_time_ms REAL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (task_id) REFERENCES tasks(id)
                )
                CREATE TABLE IF NOT EXISTS feedback (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    rating INTEGER,
                    comment TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (task_id) REFERENCES tasks(id)
                )
                CREATE TABLE IF NOT EXISTS patterns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    pattern_type TEXT NOT NULL,
                    pattern_key TEXT NOT NULL,
                    pattern_value TEXT,
                    weight REAL DEFAULT 1.0,
                    occurrences INTEGER DEFAULT 1,
                    last_used TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(pattern_type, pattern_key)
                )
        Log a task execution.
        
        Returns the task ID.
                INSERT INTO tasks 
                (session_id, request, plan_reasoning, skills_used, success, response, execution_time_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?)
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO skill_executions
                (task_id, skill_name, inputs, outputs, success, error, execution_time_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?)
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO feedback (task_id, rating, comment)
                VALUES (?, ?, ?)
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE patterns 
                SET weight = weight + ?,
                    occurrences = occurrences + 1,
                    last_used = CURRENT_TIMESTAMP,
                    pattern_value = ?
                WHERE pattern_type = ? AND pattern_key = ?
                    INSERT INTO patterns (pattern_type, pattern_key, pattern_value, weight)
                    VALUES (?, ?, ?, ?)
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT pattern_key, pattern_value, weight, occurrences
                FROM patterns
                WHERE pattern_type = ?
                ORDER BY weight DESC, occurrences DESC
                LIMIT ?
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT skill_name, 
                       COUNT(*) as total,
                       SUM(success) as successes,
                       AVG(execution_time_ms) as avg_time
                FROM skill_executions
                GROUP BY skill_name
                ORDER BY total DESC
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            if session_id:
                cursor = await db.execute("""
                    SELECT * FROM tasks
                    WHERE session_id = ?
                    ORDER BY created_at DESC
                    LIMIT ?
                    SELECT * FROM tasks
                    ORDER BY created_at DESC
                    LIMIT ?
        await self._ensure_initialized()
        
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            
            cursor = await db.execute("""
                SELECT * FROM tasks
                WHERE request LIKE ?
                ORDER BY created_at DESC
                LIMIT ?