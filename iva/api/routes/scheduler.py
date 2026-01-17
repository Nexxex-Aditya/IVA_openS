from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from typing import Optional

from iva.scheduler import get_scheduler, JobFrequency

router = APIRouter()

class CreateJobRequest(BaseModel):
    name: str
    task: str
    schedule: Optional[str] = None
    frequency: str = "daily"
    on_error: str = "log"
    max_retries: int = 3
    timeout_seconds: int = 300
    metadata: dict = {}

class JobResponse(BaseModel):
    id: str
    name: str
    task: str
    schedule: str
    frequency: str
    enabled: bool
    next_run: Optional[str]
    run_count: int
    error_count: int

@router.get("/jobs")
async def list_jobs():
    scheduler = get_scheduler()
    jobs = scheduler.list_jobs()
    
    return {
        "job_count": len(jobs),
        "jobs": [
            {
                "id": j.id,
                "name": j.name,
                "task": j.task[:100],
                "schedule": j.schedule,
                "frequency": j.frequency.value,
                "enabled": j.enabled,
                "next_run": j.next_run,
                "run_count": j.run_count,
                "error_count": j.error_count
            }
            for j in jobs
        ]
    }

@router.post("/jobs")
async def create_job(request: CreateJobRequest):
    scheduler = get_scheduler()
    
    try:
        frequency = JobFrequency(request.frequency)
    except ValueError:
        frequency = JobFrequency.DAILY
    
    job = scheduler.add_job(
        name=request.name,
        task=request.task,
        schedule=request.schedule,
        frequency=frequency,
        on_error=request.on_error,
        max_retries=request.max_retries,
        timeout_seconds=request.timeout_seconds,
        metadata=request.metadata
    )
    
    return {
        "success": True,
        "message": f"Job '{job.name}' created",
        "job_id": job.id,
        "next_run": job.next_run
    }

@router.get("/jobs/{job_id}")
async def get_job(job_id: str):
    scheduler = get_scheduler()
    job = scheduler.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    return job.to_dict()

@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str):
    scheduler = get_scheduler()
    
    if scheduler.remove_job(job_id):
        return {"success": True, "message": "Job deleted"}
    else:
        raise HTTPException(status_code=404, detail="Job not found")

@router.post("/jobs/{job_id}/run")
async def run_job_now(job_id: str):
    scheduler = get_scheduler()
    job = scheduler.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    execution = await scheduler.execute_job(job)
    
    return {
        "success": execution.status.value == "completed",
        "execution_id": execution.id,
        "status": execution.status.value,
        "result": execution.result,
        "error": execution.error,
        "duration_ms": execution.duration_ms
    }

@router.post("/jobs/{job_id}/enable")
async def enable_job(job_id: str):
    scheduler = get_scheduler()
    job = scheduler.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job.enabled = True
    await scheduler.save_job(job)
    
    return {"success": True, "message": "Job enabled"}

@router.post("/jobs/{job_id}/disable")
async def disable_job(job_id: str):
    scheduler = get_scheduler()
    job = scheduler.get_job(job_id)
    
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    
    job.enabled = False
    await scheduler.save_job(job)
    
    return {"success": True, "message": "Job disabled"}

@router.get("/scheduler/status")
async def scheduler_status():
    scheduler = get_scheduler()
    
    return {
        "running": scheduler.running,
        "total_jobs": len(scheduler.jobs),
        "enabled_jobs": sum(1 for j in scheduler.jobs.values() if j.enabled),
        "pending_jobs": sum(1 for j in scheduler.jobs.values() if j.enabled and j.next_run)
    }

@router.post("/scheduler/start")
async def start_scheduler():
    scheduler = get_scheduler()
    await scheduler.start()
    return {"success": True, "message": "Scheduler started"}

@router.post("/scheduler/stop")
async def stop_scheduler():
    scheduler = get_scheduler()
    await scheduler.stop()
    return {"success": True, "message": "Scheduler stopped"}