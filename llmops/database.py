"""Database operations for LLMOps Dashboard."""

import sqlite3
import json
from datetime import datetime, date, timedelta
from pathlib import Path
from typing import Optional
from contextlib import contextmanager

from .models import Request, DailySummary, Provider, Budget


class Database:
    """SQLite database for storing LLM request data."""
    
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or Path.home() / ".llmops" / "data.db"
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()
    
    @contextmanager
    def _get_conn(self):
        """Get database connection."""
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()
    
    def _init_db(self):
        """Initialize database schema."""
        with self._get_conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS requests (
                    id TEXT PRIMARY KEY,
                    timestamp TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    input_tokens INTEGER NOT NULL,
                    output_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    cost REAL NOT NULL,
                    tags TEXT,
                    latency_ms INTEGER,
                    success INTEGER DEFAULT 1,
                    error TEXT,
                    prompt_preview TEXT,
                    response_preview TEXT
                );
                
                CREATE INDEX IF NOT EXISTS idx_requests_timestamp ON requests(timestamp);
                CREATE INDEX IF NOT EXISTS idx_requests_provider ON requests(provider);
                CREATE INDEX IF NOT EXISTS idx_requests_model ON requests(model);
                
                CREATE TABLE IF NOT EXISTS daily_summaries (
                    date TEXT NOT NULL,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    total_requests INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    total_input_tokens INTEGER NOT NULL,
                    total_output_tokens INTEGER NOT NULL,
                    total_cost REAL NOT NULL,
                    avg_latency_ms REAL,
                    error_count INTEGER DEFAULT 0,
                    PRIMARY KEY (date, provider, model)
                );
                
                CREATE TABLE IF NOT EXISTS budgets (
                    id INTEGER PRIMARY KEY,
                    monthly_limit REAL NOT NULL,
                    alert_threshold REAL DEFAULT 0.8,
                    hard_limit INTEGER DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                
                CREATE TABLE IF NOT EXISTS alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    type TEXT NOT NULL,
                    message TEXT NOT NULL,
                    acknowledged INTEGER DEFAULT 0
                );
            """)
    
    def add_request(self, request: Request):
        """Add a request to the database."""
        with self._get_conn() as conn:
            conn.execute("""
                INSERT INTO requests (
                    id, timestamp, provider, model, input_tokens, output_tokens,
                    total_tokens, cost, tags, latency_ms, success, error,
                    prompt_preview, response_preview
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                request.id,
                request.timestamp.isoformat(),
                request.provider.value,
                request.model,
                request.input_tokens,
                request.output_tokens,
                request.total_tokens,
                request.cost,
                json.dumps(request.tags),
                request.latency_ms,
                1 if request.success else 0,
                request.error,
                request.prompt_preview,
                request.response_preview,
            ))
    
    def get_requests(
        self,
        start_date: Optional[datetime] = None,
        end_date: Optional[datetime] = None,
        provider: Optional[str] = None,
        model: Optional[str] = None,
        limit: int = 100
    ) -> list[Request]:
        """Get requests with optional filters."""
        query = "SELECT * FROM requests WHERE 1=1"
        params = []
        
        if start_date:
            query += " AND timestamp >= ?"
            params.append(start_date.isoformat())
        
        if end_date:
            query += " AND timestamp <= ?"
            params.append(end_date.isoformat())
        
        if provider:
            query += " AND provider = ?"
            params.append(provider)
        
        if model:
            query += " AND model = ?"
            params.append(model)
        
        query += " ORDER BY timestamp DESC LIMIT ?"
        params.append(limit)
        
        with self._get_conn() as conn:
            rows = conn.execute(query, params).fetchall()
        
        return [self._row_to_request(row) for row in rows]
    
    def _row_to_request(self, row) -> Request:
        """Convert database row to Request object."""
        return Request(
            id=row["id"],
            timestamp=datetime.fromisoformat(row["timestamp"]),
            provider=Provider(row["provider"]),
            model=row["model"],
            input_tokens=row["input_tokens"],
            output_tokens=row["output_tokens"],
            total_tokens=row["total_tokens"],
            cost=row["cost"],
            tags=json.loads(row["tags"]) if row["tags"] else [],
            latency_ms=row["latency_ms"],
            success=bool(row["success"]),
            error=row["error"],
            prompt_preview=row["prompt_preview"],
            response_preview=row["response_preview"],
        )
    
    def get_summary(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> dict:
        """Get aggregated summary statistics."""
        if not start_date:
            start_date = date.today().replace(day=1)  # Start of month
        if not end_date:
            end_date = date.today()
        
        with self._get_conn() as conn:
            row = conn.execute("""
                SELECT 
                    COUNT(*) as total_requests,
                    SUM(total_tokens) as total_tokens,
                    SUM(input_tokens) as total_input_tokens,
                    SUM(output_tokens) as total_output_tokens,
                    SUM(cost) as total_cost,
                    AVG(latency_ms) as avg_latency,
                    SUM(CASE WHEN success = 0 THEN 1 ELSE 0 END) as error_count
                FROM requests
                WHERE date(timestamp) >= ? AND date(timestamp) <= ?
            """, (start_date.isoformat(), end_date.isoformat())).fetchone()
        
        return {
            "total_requests": row["total_requests"] or 0,
            "total_tokens": row["total_tokens"] or 0,
            "total_input_tokens": row["total_input_tokens"] or 0,
            "total_output_tokens": row["total_output_tokens"] or 0,
            "total_cost": round(row["total_cost"] or 0, 4),
            "avg_latency_ms": round(row["avg_latency"] or 0, 2),
            "error_count": row["error_count"] or 0,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
        }
    
    def get_costs_by_model(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> list[dict]:
        """Get costs grouped by model."""
        if not start_date:
            start_date = date.today().replace(day=1)
        if not end_date:
            end_date = date.today()
        
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT 
                    model,
                    COUNT(*) as requests,
                    SUM(total_tokens) as tokens,
                    SUM(cost) as cost
                FROM requests
                WHERE date(timestamp) >= ? AND date(timestamp) <= ?
                GROUP BY model
                ORDER BY cost DESC
            """, (start_date.isoformat(), end_date.isoformat())).fetchall()
        
        return [
            {
                "model": row["model"],
                "requests": row["requests"],
                "tokens": row["tokens"],
                "cost": round(row["cost"], 4),
            }
            for row in rows
        ]
    
    def get_costs_by_provider(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> list[dict]:
        """Get costs grouped by provider."""
        if not start_date:
            start_date = date.today().replace(day=1)
        if not end_date:
            end_date = date.today()
        
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT 
                    provider,
                    COUNT(*) as requests,
                    SUM(total_tokens) as tokens,
                    SUM(cost) as cost
                FROM requests
                WHERE date(timestamp) >= ? AND date(timestamp) <= ?
                GROUP BY provider
                ORDER BY cost DESC
            """, (start_date.isoformat(), end_date.isoformat())).fetchall()
        
        return [
            {
                "provider": row["provider"],
                "requests": row["requests"],
                "tokens": row["tokens"],
                "cost": round(row["cost"], 4),
            }
            for row in rows
        ]
    
    def get_costs_by_tag(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None
    ) -> list[dict]:
        """Get costs grouped by tag."""
        if not start_date:
            start_date = date.today().replace(day=1)
        if not end_date:
            end_date = date.today()
        
        # This is a bit complex since tags are stored as JSON
        requests = self.get_requests(
            start_date=datetime.combine(start_date, datetime.min.time()),
            end_date=datetime.combine(end_date, datetime.max.time()),
            limit=10000
        )
        
        tag_costs = {}
        for req in requests:
            for tag in req.tags or ["untagged"]:
                if tag not in tag_costs:
                    tag_costs[tag] = {"requests": 0, "tokens": 0, "cost": 0}
                tag_costs[tag]["requests"] += 1
                tag_costs[tag]["tokens"] += req.total_tokens
                tag_costs[tag]["cost"] += req.cost
        
        return [
            {"tag": tag, **data}
            for tag, data in sorted(tag_costs.items(), key=lambda x: x[1]["cost"], reverse=True)
        ]
    
    def get_daily_costs(
        self,
        days: int = 30
    ) -> list[dict]:
        """Get daily cost breakdown."""
        start_date = date.today() - timedelta(days=days)
        
        with self._get_conn() as conn:
            rows = conn.execute("""
                SELECT 
                    date(timestamp) as date,
                    COUNT(*) as requests,
                    SUM(cost) as cost
                FROM requests
                WHERE date(timestamp) >= ?
                GROUP BY date(timestamp)
                ORDER BY date
            """, (start_date.isoformat(),)).fetchall()
        
        return [
            {
                "date": row["date"],
                "requests": row["requests"],
                "cost": round(row["cost"], 4),
            }
            for row in rows
        ]
    
    def set_budget(self, monthly_limit: float, alert_threshold: float = 0.8):
        """Set or update budget."""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM budgets")
            conn.execute("""
                INSERT INTO budgets (monthly_limit, alert_threshold, created_at)
                VALUES (?, ?, ?)
            """, (monthly_limit, alert_threshold, datetime.now().isoformat()))
    
    def get_budget(self) -> Optional[Budget]:
        """Get current budget."""
        with self._get_conn() as conn:
            row = conn.execute("SELECT * FROM budgets ORDER BY id DESC LIMIT 1").fetchone()
        
        if not row:
            return None
        
        # Calculate current spend
        summary = self.get_summary()
        
        return Budget(
            monthly_limit=row["monthly_limit"],
            alert_threshold=row["alert_threshold"],
            hard_limit=bool(row["hard_limit"]),
            current_spend=summary["total_cost"],
            period_start=date.today().replace(day=1),
        )
    
    def reset(self):
        """Reset all data."""
        with self._get_conn() as conn:
            conn.execute("DELETE FROM requests")
            conn.execute("DELETE FROM daily_summaries")
            conn.execute("DELETE FROM alerts")
