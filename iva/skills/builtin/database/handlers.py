from __future__ import annotations

import logging
import os
import re
from typing import Any, Optional

logger = logging.getLogger(__name__)

try:
    import aiosqlite
    AIOSQLITE_AVAILABLE = True
except ImportError:
    AIOSQLITE_AVAILABLE = False
    logger.warning("aiosqlite not available")

DANGEROUS_PATTERNS = [
    r'\bDROP\s+TABLE\b',
    r'\bDROP\s+DATABASE\b',
    r'\bTRUNCATE\b',
    r'\bALTER\s+TABLE\b.*\bDROP\b',
    r'--',
    r';.*;',
]

def validate_sql(sql: str, allow_write: bool = False) -> tuple[bool, str]:
    sql_upper = sql.upper().strip()
    
    for pattern in DANGEROUS_PATTERNS:
        if re.search(pattern, sql_upper):
            return False, f"Dangerous SQL pattern detected"
    
    if sql_upper.startswith('SELECT'):
        return True, ""
    
    if sql_upper.startswith(('INSERT', 'UPDATE', 'DELETE')):
        if allow_write:
            return True, ""
        return False, "Write operations require explicit confirmation"
    
    if sql_upper.startswith('CREATE TABLE'):
        if allow_write:
            return True, ""
        return False, "Table creation requires explicit confirmation"
    
    return False, "Only SELECT queries are allowed by default"

async def database_action(
    action: str,
    database: str = "./data/app.db",
    query: Optional[str] = None,
    table: Optional[str] = None,
    data: Optional[dict[str, Any]] = None,
    where: Optional[str] = None,
    allow_write: bool = False,
    **kwargs
) -> dict[str, Any]:
    if not AIOSQLITE_AVAILABLE:
        return {
            "success": False,
            "error": "aiosqlite is required. Install with: pip install aiosqlite"
        }
    
    db_dir = os.path.dirname(database)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)
    
    try:
        if action == "query":
            return await execute_query(database, query)
        elif action == "insert":
            return await insert_data(database, table, data, allow_write)
        elif action == "update":
            return await update_data(database, table, data, where, allow_write)
        elif action == "delete":
            return await delete_data(database, table, where, allow_write)
        elif action == "create_table":
            return await create_table(database, table, data, allow_write)
        elif action == "list_tables":
            return await list_tables(database)
        elif action == "describe_table":
            return await describe_table(database, table)
        else:
            return {"success": False, "error": f"Unknown action: {action}"}
    except Exception as e:
        logger.exception(f"Database action failed: {action}")
        return {"success": False, "error": str(e)}

async def execute_query(database: str, query: str) -> dict[str, Any]:
    if not query:
        return {"success": False, "error": "No query provided"}
    
    is_safe, error = validate_sql(query, allow_write=False)
    if not is_safe:
        return {"success": False, "error": error}
    
    try:
        async with aiosqlite.connect(database) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(query)
            rows = await cursor.fetchall()
            
            columns = [description[0] for description in cursor.description] if cursor.description else []
            
            results = [dict(row) for row in rows]
            
            return {
                "success": True,
                "columns": columns,
                "row_count": len(results),
                "rows": results[:1000]
            }
            
    except Exception as e:
        return {"success": False, "error": f"Query failed: {str(e)}"}

async def insert_data(
    database: str,
    table: str,
    data: dict[str, Any],
    allow_write: bool
) -> dict[str, Any]:
    if not table:
        return {"success": False, "error": "No table specified"}
    if not data:
        return {"success": False, "error": "No data provided"}
    if not allow_write:
        return {"success": False, "error": "Insert requires allow_write=True"}
    
    try:
        columns = list(data.keys())
        placeholders = ', '.join(['?' for _ in columns])
        values = list(data.values())
        
        query = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
        
        async with aiosqlite.connect(database) as db:
            cursor = await db.execute(query, values)
            await db.commit()
            
            return {
                "success": True,
                "message": f"Inserted 1 row into {table}",
                "last_id": cursor.lastrowid
            }
            
    except Exception as e:
        return {"success": False, "error": f"Insert failed: {str(e)}"}

async def update_data(
    database: str,
    table: str,
    data: dict[str, Any],
    where: str,
    allow_write: bool
) -> dict[str, Any]:
    if not table:
        return {"success": False, "error": "No table specified"}
    if not data:
        return {"success": False, "error": "No data provided"}
    if not where:
        return {"success": False, "error": "WHERE clause required for safety"}
    if not allow_write:
        return {"success": False, "error": "Update requires allow_write=True"}
    
    try:
        set_clause = ', '.join([f"{k} = ?" for k in data.keys()])
        values = list(data.values())
        
        query = f"UPDATE {table} SET {set_clause} WHERE {where}"
        
        async with aiosqlite.connect(database) as db:
            cursor = await db.execute(query, values)
            await db.commit()
            
            return {
                "success": True,
                "message": f"Updated {cursor.rowcount} rows in {table}",
                "rows_affected": cursor.rowcount
            }
            
    except Exception as e:
        return {"success": False, "error": f"Update failed: {str(e)}"}

async def delete_data(
    database: str,
    table: str,
    where: str,
    allow_write: bool
) -> dict[str, Any]:
    if not table:
        return {"success": False, "error": "No table specified"}
    if not where:
        return {"success": False, "error": "WHERE clause required for safety"}
    if not allow_write:
        return {"success": False, "error": "Delete requires allow_write=True"}
    
    try:
        query = f"DELETE FROM {table} WHERE {where}"
        
        async with aiosqlite.connect(database) as db:
            cursor = await db.execute(query)
            await db.commit()
            
            return {
                "success": True,
                "message": f"Deleted {cursor.rowcount} rows from {table}",
                "rows_affected": cursor.rowcount
            }
            
    except Exception as e:
        return {"success": False, "error": f"Delete failed: {str(e)}"}

async def create_table(
    database: str,
    table: str,
    schema: dict[str, str],
    allow_write: bool
) -> dict[str, Any]:
    if not table:
        return {"success": False, "error": "No table name specified"}
    if not schema:
        return {"success": False, "error": "No schema provided"}
    if not allow_write:
        return {"success": False, "error": "Create table requires allow_write=True"}
    
    try:
        columns = []
        for col_name, col_type in schema.items():
            columns.append(f"{col_name} {col_type}")
        
        query = f"CREATE TABLE IF NOT EXISTS {table} ({', '.join(columns)})"
        
        async with aiosqlite.connect(database) as db:
            await db.execute(query)
            await db.commit()
            
            return {
                "success": True,
                "message": f"Table '{table}' created",
                "columns": list(schema.keys())
            }
            
    except Exception as e:
        return {"success": False, "error": f"Create table failed: {str(e)}"}

async def list_tables(database: str) -> dict[str, Any]:
    try:
        async with aiosqlite.connect(database) as db:
            cursor = await db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name"
            )
            rows = await cursor.fetchall()
            
            tables = [row[0] for row in rows if not row[0].startswith('sqlite_')]
            
            return {
                "success": True,
                "table_count": len(tables),
                "tables": tables
            }
            
    except Exception as e:
        return {"success": False, "error": f"Failed to list tables: {str(e)}"}

async def describe_table(database: str, table: str) -> dict[str, Any]:
    if not table:
        return {"success": False, "error": "No table specified"}
    
    try:
        async with aiosqlite.connect(database) as db:
            cursor = await db.execute(f"PRAGMA table_info({table})")
            rows = await cursor.fetchall()
            
            if not rows:
                return {"success": False, "error": f"Table '{table}' not found"}
            
            columns = []
            for row in rows:
                columns.append({
                    "name": row[1],
                    "type": row[2],
                    "not_null": bool(row[3]),
                    "default": row[4],
                    "primary_key": bool(row[5])
                })
            
            count_cursor = await db.execute(f"SELECT COUNT(*) FROM {table}")
            count = (await count_cursor.fetchone())[0]
            
            return {
                "success": True,
                "table": table,
                "column_count": len(columns),
                "row_count": count,
                "columns": columns
            }
            
    except Exception as e:
        return {"success": False, "error": f"Failed to describe table: {str(e)}"}