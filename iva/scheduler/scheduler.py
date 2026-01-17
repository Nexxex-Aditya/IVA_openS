from __future__ import annotations

import asyncio
import json
import logging
import os
from datetime import datetime, timedelta
from typing import Any, Callable, Optional
from dataclasses import dataclass, field, asdict
from enum import Enum
import threading

logger = logging.getLogger(__name__)

class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

class JobFrequency(str, Enum):
    ONCE = "once"
    MINUTELY = "minutely"
    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    CRON = "cron"

@dataclass
class ScheduledJob:
    id: str
    name: str
    task: str
    schedule: str
    frequency: JobFrequency = JobFrequency.ONCE
    enabled: bool = True
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    last_run: Optional[str] = None
    next_run: Optional[str] = None
    run_count: int = 0
    error_count: int = 0
    last_error: Optional[str] = None
    on_error: str = "log"
    max_retries: int = 3
    timeout_seconds: int = 300
    metadata: dict = field(default_factory=dict)
    
    def to_dict(self) -> dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: dict) -> "ScheduledJob":
        return cls(**data)

@dataclass 
class JobExecution:
    id: str
    job_id: str
    started_at: str
    completed_at: Optional[str] = None
    status: JobStatus = JobStatus.PENDING
    result: Optional[str] = None
    error: Optional[str] = None
    duration_ms: Optional[int] = None

class CronParser:
    
    @staticmethod
    def parse(expression: str) -> dict:
        parts = expression.split()
        if len(parts) != 5:
            raise ValueError(f"Invalid cron expression: {expression}")
        
        return {
            "minute": parts[0],
            "hour": parts[1],
            "day": parts[2],
            "month": parts[3],
            "weekday": parts[4]
        }
    
    @staticmethod
    def matches(expression: str, dt: datetime) -> bool:
        try:
            cron = CronParser.parse(expression)
        except ValueError:
            return False
        
        def matches_field(field: str, value: int) -> bool:
            if field == "*":
                return True
            if field.isdigit():
                return int(field) == value
            if "/" in field:
                _, step = field.split("/")
                return value % int(step) == 0
            if "-" in field:
                start, end = field.split("-")
                return int(start) <= value <= int(end)
            if "," in field:
                return value in [int(v) for v in field.split(",")]
            return False
        
        return (
            matches_field(cron["minute"], dt.minute) and
            matches_field(cron["hour"], dt.hour) and
            matches_field(cron["day"], dt.day) and
            matches_field(cron["month"], dt.month) and
            matches_field(cron["weekday"], dt.weekday())
        )
    
    @staticmethod
    def next_run(expression: str, after: datetime = None) -> datetime:
        if after is None:
            after = datetime.utcnow()
        
        check_time = after + timedelta(minutes=1)
        for _ in range(366 * 24 * 60):
            if CronParser.matches(expression, check_time):
                return check_time
            check_time += timedelta(minutes=1)
        
        return after + timedelta(days=1)

class Scheduler:
    
    def __init__(self, db_path: str = "./data/scheduler.db"):
        self.db_path = db_path
        self.jobs: dict[str, ScheduledJob] = {}
        self.running = False
        self._task: Optional[asyncio.Task] = None
        self._lock = threading.Lock()
        self._job_handlers: dict[str, Callable] = {}
        
        os.makedirs(os.path.dirname(db_path) or ".", exist_ok=True)
    
    async def _ensure_db(self):
        import aiosqlite
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    data TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                CREATE TABLE IF NOT EXISTS executions (
                    id TEXT PRIMARY KEY,
                    job_id TEXT NOT NULL,
                    started_at TIMESTAMP,
                    completed_at TIMESTAMP,
                    status TEXT,
                    result TEXT,
                    error TEXT,
                    duration_ms INTEGER,
                    FOREIGN KEY (job_id) REFERENCES jobs(id)
                )
        import aiosqlite
        
        await self._ensure_db()
        
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT id, data FROM jobs")
            rows = await cursor.fetchall()
            
            for row in rows:
                try:
                    data = json.loads(row[1])
                    job = ScheduledJob.from_dict(data)
                    self.jobs[job.id] = job
                except Exception as e:
                    logger.error(f"Failed to load job {row[0]}: {e}")
        
        logger.info(f"Loaded {len(self.jobs)} scheduled jobs")
    
    async def save_job(self, job: ScheduledJob):
        import aiosqlite
        
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "INSERT OR REPLACE INTO jobs (id, data) VALUES (?, ?)",
                (job.id, json.dumps(job.to_dict()))
            )
            await db.commit()
    
    def add_job(
        self,
        name: str,
        task: str,
        schedule: str = None,
        frequency: JobFrequency = JobFrequency.DAILY,
        on_error: str = "log",
        max_retries: int = 3,
        timeout_seconds: int = 300,
        metadata: dict = None
    ) -> ScheduledJob:
        import uuid
        
        job_id = str(uuid.uuid4())[:8]
        
        next_run = None
        if frequency == JobFrequency.CRON and schedule:
            next_run = CronParser.next_run(schedule).isoformat()
        elif frequency == JobFrequency.ONCE:
            next_run = datetime.utcnow().isoformat()
        else:
            now = datetime.utcnow()
            if frequency == JobFrequency.MINUTELY:
                next_run = (now + timedelta(minutes=1)).isoformat()
            elif frequency == JobFrequency.HOURLY:
                next_run = (now + timedelta(hours=1)).isoformat()
            elif frequency == JobFrequency.DAILY:
                next_run = (now + timedelta(days=1)).replace(hour=9, minute=0).isoformat()
            elif frequency == JobFrequency.WEEKLY:
                next_run = (now + timedelta(weeks=1)).isoformat()
        
        job = ScheduledJob(
            id=job_id,
            name=name,
            task=task,
            schedule=schedule or "",
            frequency=frequency,
            next_run=next_run,
            on_error=on_error,
            max_retries=max_retries,
            timeout_seconds=timeout_seconds,
            metadata=metadata or {}
        )
        
        with self._lock:
            self.jobs[job_id] = job
        
        asyncio.create_task(self.save_job(job))
        
        logger.info(f"Added job: {name} ({job_id}), next run: {next_run}")
        return job
    
    def remove_job(self, job_id: str) -> bool:
        with self._lock:
            if job_id in self.jobs:
                del self.jobs[job_id]
                return True
        return False
    
    def get_job(self, job_id: str) -> Optional[ScheduledJob]:
        return self.jobs.get(job_id)
    
    def list_jobs(self) -> list[ScheduledJob]:
        return list(self.jobs.values())
    
    def register_handler(self, task_pattern: str, handler: Callable):
        self._job_handlers[task_pattern] = handler
    
    async def execute_job(self, job: ScheduledJob) -> JobExecution:
        import uuid
        
        execution = JobExecution(
            id=str(uuid.uuid4())[:8],
            job_id=job.id,
            started_at=datetime.utcnow().isoformat(),
            status=JobStatus.RUNNING
        )
        
        logger.info(f"Executing job: {job.name} ({job.id})")
        
        try:
            handler = None
            for pattern, h in self._job_handlers.items():
                if pattern in job.task or pattern == "*":
                    handler = h
                    break
            
            if handler:
                result = await asyncio.wait_for(
                    handler(job.task, job.metadata),
                    timeout=job.timeout_seconds
                )
                execution.result = str(result) if result else "Success"
                execution.status = JobStatus.COMPLETED
            else:
                from iva.core.brain import Brain
                brain = Brain()
                response = await brain.process(job.task)
                execution.result = response.content
                execution.status = JobStatus.COMPLETED if response.success else JobStatus.FAILED
            
            job.last_run = datetime.utcnow().isoformat()
            job.run_count += 1
            
        except asyncio.TimeoutError:
            execution.status = JobStatus.FAILED
            execution.error = f"Job timed out after {job.timeout_seconds} seconds"
            job.error_count += 1
            job.last_error = execution.error
            
        except Exception as e:
            execution.status = JobStatus.FAILED
            execution.error = str(e)
            job.error_count += 1
            job.last_error = str(e)
            logger.exception(f"Job failed: {job.name}")
        
        execution.completed_at = datetime.utcnow().isoformat()
        
        started = datetime.fromisoformat(execution.started_at)
        completed = datetime.fromisoformat(execution.completed_at)
        execution.duration_ms = int((completed - started).total_seconds() * 1000)
        
        if job.frequency == JobFrequency.CRON:
            job.next_run = CronParser.next_run(job.schedule).isoformat()
        elif job.frequency != JobFrequency.ONCE:
            now = datetime.utcnow()
            if job.frequency == JobFrequency.MINUTELY:
                job.next_run = (now + timedelta(minutes=1)).isoformat()
            elif job.frequency == JobFrequency.HOURLY:
                job.next_run = (now + timedelta(hours=1)).isoformat()
            elif job.frequency == JobFrequency.DAILY:
                job.next_run = (now + timedelta(days=1)).isoformat()
            elif job.frequency == JobFrequency.WEEKLY:
                job.next_run = (now + timedelta(weeks=1)).isoformat()
        
        await self.save_job(job)
        
        if execution.status == JobStatus.FAILED:
            await self._handle_error(job, execution)
        
        return execution
    
    async def _handle_error(self, job: ScheduledJob, execution: JobExecution):
        if job.on_error == "retry" and job.error_count <= job.max_retries:
            logger.info(f"Retrying job {job.name} (attempt {job.error_count}/{job.max_retries})")
            await asyncio.sleep(5)
            await self.execute_job(job)
            
        elif job.on_error == "notify":
            logger.warning(f"Job {job.name} failed - notification would be sent")
            
        elif job.on_error == "escalate":
            logger.error(f"Job {job.name} failed - escalating to human")
            job.enabled = False
            job.metadata["needs_review"] = True
            await self.save_job(job)
    
    async def _run_loop(self):
        while self.running:
            now = datetime.utcnow()
            
            for job in list(self.jobs.values()):
                if not job.enabled:
                    continue
                
                if job.next_run:
                    next_run = datetime.fromisoformat(job.next_run)
                    if now >= next_run:
                        asyncio.create_task(self.execute_job(job))
            
            await asyncio.sleep(30)
    
    async def start(self):
        if self.running:
            return
        
        await self.load_jobs()
        self.running = True
        self._task = asyncio.create_task(self._run_loop())
        logger.info("Scheduler started")
    
    async def stop(self):
        self.running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        logger.info("Scheduler stopped")

_scheduler: Optional[Scheduler] = None

def get_scheduler() -> Scheduler:
    global _scheduler
    if _scheduler is None:
        _scheduler = Scheduler()
    return _scheduler