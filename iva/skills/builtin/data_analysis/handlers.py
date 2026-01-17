from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pandas as pd

def execute_analysis(
    operation: str,
    file_path: str,
    columns: Optional[list[str]] = None,
    filter_expr: str = "",
    n_rows: int = 10
) -> dict[str, Any]:
    try:
        df = _load_data(file_path)
        
        if df is None:
            return {
                "result": None,
                "success": False,
                "error": f"Could not load file: {file_path}"
            }
        
        if columns:
            valid_cols = [c for c in columns if c in df.columns]
            if not valid_cols:
                return {
                    "result": None,
                    "success": False,
                    "error": f"None of the specified columns found. Available: {list(df.columns)}"
                }
            df = df[valid_cols]
        
        if operation == "load":
            return _op_load(df, file_path)
        elif operation == "summary":
            return _op_summary(df)
        elif operation == "describe":
            return _op_describe(df)
        elif operation == "head":
            return _op_head(df, n_rows)
        elif operation == "columns":
            return _op_columns(df)
        elif operation == "filter":
            return _op_filter(df, filter_expr)
        elif operation == "value_counts":
            return _op_value_counts(df, columns)
        elif operation == "correlation":
            return _op_correlation(df)
        else:
            return {
                "result": None,
                "success": False,
                "error": f"Unknown operation: {operation}"
            }
    
    except Exception as e:
        return {
            "result": None,
            "success": False,
            "error": str(e)
        }

def _load_data(file_path: str) -> Optional[pd.DataFrame]:
    path = Path(file_path)
    
    if not path.exists():
        return None
    
    ext = path.suffix.lower()
    
    if ext == ".csv":
        return pd.read_csv(path)
    elif ext in [".xlsx", ".xls"]:
        return pd.read_excel(path)
    else:
        return pd.read_csv(path)

def _op_load(df: pd.DataFrame, file_path: str) -> dict[str, Any]:
    return {
        "result": {
            "file": file_path,
            "rows": len(df),
            "columns": len(df.columns),
            "column_names": list(df.columns),
            "dtypes": {col: str(dtype) for col, dtype in df.dtypes.items()},
            "memory_usage": f"{df.memory_usage(deep=True).sum() / 1024:.2f} KB"
        },
        "success": True,
        "summary": f"Loaded {len(df)} rows × {len(df.columns)} columns"
    }

def _op_summary(df: pd.DataFrame) -> dict[str, Any]:
    summary = {
        "shape": {"rows": len(df), "columns": len(df.columns)},
        "columns": {},
        "missing_values": {},
        "numeric_summary": {}
    }
    
    for col in df.columns:
        col_info = {
            "dtype": str(df[col].dtype),
            "non_null": int(df[col].notna().sum()),
            "null": int(df[col].isna().sum()),
            "unique": int(df[col].nunique())
        }
        
        if df[col].dtype in ['int64', 'float64', 'int32', 'float32']:
            col_info.update({
                "min": float(df[col].min()) if not pd.isna(df[col].min()) else None,
                "max": float(df[col].max()) if not pd.isna(df[col].max()) else None,
                "mean": float(df[col].mean()) if not pd.isna(df[col].mean()) else None,
                "median": float(df[col].median()) if not pd.isna(df[col].median()) else None,
            })
        elif df[col].dtype == 'object':
            col_info["sample_values"] = df[col].dropna().head(5).tolist()
        
        summary["columns"][col] = col_info
        
        if df[col].isna().sum() > 0:
            summary["missing_values"][col] = int(df[col].isna().sum())
    
    return {
        "result": summary,
        "success": True,
        "summary": f"Data has {len(df)} rows, {len(df.columns)} columns, {sum(summary['missing_values'].values()) if summary['missing_values'] else 0} missing values"
    }

def _op_describe(df: pd.DataFrame) -> dict[str, Any]:
    numeric_df = df.select_dtypes(include=['number'])
    
    if numeric_df.empty:
        return {
            "result": {"message": "No numeric columns found"},
            "success": True,
            "summary": "No numeric columns to describe"
        }
    
    desc = numeric_df.describe().to_dict()
    
    for col in desc:
        desc[col] = {k: float(v) if not pd.isna(v) else None for k, v in desc[col].items()}
    
    return {
        "result": desc,
        "success": True,
        "summary": f"Described {len(numeric_df.columns)} numeric columns"
    }

def _op_head(df: pd.DataFrame, n_rows: int) -> dict[str, Any]:
    head_df = df.head(n_rows)
    
    records = head_df.to_dict(orient='records')
    
    for record in records:
        for key, value in record.items():
            if pd.isna(value):
                record[key] = None
    
    return {
        "result": {
            "rows": records,
            "columns": list(df.columns),
            "showing": len(records),
            "total": len(df)
        },
        "success": True,
        "summary": f"Showing first {len(records)} of {len(df)} rows"
    }

def _op_columns(df: pd.DataFrame) -> dict[str, Any]:
    columns = []
    for col in df.columns:
        columns.append({
            "name": col,
            "dtype": str(df[col].dtype),
            "non_null": int(df[col].notna().sum()),
            "null_percent": f"{(df[col].isna().sum() / len(df)) * 100:.1f}%",
            "unique": int(df[col].nunique())
        })
    
    return {
        "result": columns,
        "success": True,
        "summary": f"Found {len(columns)} columns"
    }

def _op_filter(df: pd.DataFrame, filter_expr: str) -> dict[str, Any]:
    if not filter_expr:
        return {
            "result": None,
            "success": False,
            "error": "No filter expression provided"
        }
    
    filtered_df = df.query(filter_expr)
    
    limited = filtered_df.head(100)
    records = limited.to_dict(orient='records')
    
    for record in records:
        for key, value in record.items():
            if pd.isna(value):
                record[key] = None
    
    return {
        "result": {
            "rows": records,
            "matched": len(filtered_df),
            "showing": len(records),
            "filter": filter_expr
        },
        "success": True,
        "summary": f"Filter matched {len(filtered_df)} rows (showing first {len(records)})"
    }

def _op_value_counts(df: pd.DataFrame, columns: Optional[list[str]]) -> dict[str, Any]:
    if not columns:
        cat_cols = df.select_dtypes(include=['object', 'category']).columns
        columns = list(cat_cols[:3]) if len(cat_cols) > 0 else list(df.columns[:1])
    
    result = {}
    for col in columns:
        if col in df.columns:
            vc = df[col].value_counts().head(20).to_dict()
            result[col] = {str(k): int(v) for k, v in vc.items()}
    
    return {
        "result": result,
        "success": True,
        "summary": f"Value counts for {len(result)} column(s)"
    }

def _op_correlation(df: pd.DataFrame) -> dict[str, Any]:
    numeric_df = df.select_dtypes(include=['number'])
    
    if len(numeric_df.columns) < 2:
        return {
            "result": {"message": "Need at least 2 numeric columns for correlation"},
            "success": True,
            "summary": "Not enough numeric columns"
        }
    
    corr = numeric_df.corr().to_dict()
    
    for col in corr:
        corr[col] = {k: float(v) if not pd.isna(v) else None for k, v in corr[col].items()}
    
    strong = []
    cols = list(numeric_df.columns)
    for i, col1 in enumerate(cols):
        for col2 in cols[i+1:]:
            c = corr[col1][col2]
            if c is not None and abs(c) > 0.5 and abs(c) < 1:
                strong.append({
                    "columns": [col1, col2],
                    "correlation": round(c, 3)
                })
    
    return {
        "result": {
            "matrix": corr,
            "strong_correlations": strong
        },
        "success": True,
        "summary": f"Correlation matrix for {len(numeric_df.columns)} numeric columns"
    }