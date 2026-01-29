"""FastAPI web dashboard for LLMOps."""

from datetime import datetime, date, timedelta
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from .database import Database
from .models import Provider

app = FastAPI(
    title="LLMOps Dashboard",
    description="Track, analyze, and optimize LLM spending",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = Database()


class BudgetRequest(BaseModel):
    monthly_limit: float
    alert_threshold: float = 0.8


class TrackRequest(BaseModel):
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    tags: list[str] = []
    latency_ms: Optional[int] = None
    success: bool = True
    error: Optional[str] = None


@app.get("/", response_class=HTMLResponse)
async def root():
    """Serve a simple dashboard page."""
    return """
    <!DOCTYPE html>
    <html>
    <head>
        <title>LLMOps Dashboard</title>
        <style>
            * { box-sizing: border-box; margin: 0; padding: 0; }
            body { font-family: -apple-system, system-ui, sans-serif; background: #0f172a; color: #e2e8f0; }
            .container { max-width: 1200px; margin: 0 auto; padding: 2rem; }
            h1 { color: #38bdf8; margin-bottom: 2rem; }
            .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 1rem; margin-bottom: 2rem; }
            .card { background: #1e293b; padding: 1.5rem; border-radius: 12px; }
            .card h3 { color: #94a3b8; font-size: 0.875rem; margin-bottom: 0.5rem; }
            .card .value { font-size: 2rem; font-weight: bold; color: #38bdf8; }
            .card .subtitle { color: #64748b; font-size: 0.875rem; }
            table { width: 100%; border-collapse: collapse; background: #1e293b; border-radius: 12px; overflow: hidden; }
            th, td { padding: 1rem; text-align: left; border-bottom: 1px solid #334155; }
            th { background: #334155; color: #94a3b8; font-weight: 500; }
            td { color: #e2e8f0; }
            .cost { color: #4ade80; }
            .loading { color: #64748b; text-align: center; padding: 2rem; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📊 LLMOps Dashboard</h1>
            
            <div class="cards" id="summary">
                <div class="card">
                    <h3>Total Spend (MTD)</h3>
                    <div class="value" id="total-cost">$--</div>
                </div>
                <div class="card">
                    <h3>Total Requests</h3>
                    <div class="value" id="total-requests">--</div>
                </div>
                <div class="card">
                    <h3>Total Tokens</h3>
                    <div class="value" id="total-tokens">--</div>
                </div>
                <div class="card">
                    <h3>Avg Cost/Request</h3>
                    <div class="value" id="avg-cost">$--</div>
                </div>
            </div>
            
            <h2 style="color: #94a3b8; margin-bottom: 1rem;">Cost by Model</h2>
            <table id="model-table">
                <thead>
                    <tr>
                        <th>Model</th>
                        <th>Requests</th>
                        <th>Tokens</th>
                        <th>Cost</th>
                    </tr>
                </thead>
                <tbody>
                    <tr><td colspan="4" class="loading">Loading...</td></tr>
                </tbody>
            </table>
        </div>
        
        <script>
            async function loadData() {
                try {
                    // Load summary
                    const summary = await fetch('/api/summary').then(r => r.json());
                    document.getElementById('total-cost').textContent = '$' + summary.total_cost.toFixed(2);
                    document.getElementById('total-requests').textContent = summary.total_requests.toLocaleString();
                    document.getElementById('total-tokens').textContent = summary.total_tokens.toLocaleString();
                    const avgCost = summary.total_requests > 0 ? summary.total_cost / summary.total_requests : 0;
                    document.getElementById('avg-cost').textContent = '$' + avgCost.toFixed(4);
                    
                    // Load model costs
                    const models = await fetch('/api/costs/by-model').then(r => r.json());
                    const tbody = document.querySelector('#model-table tbody');
                    if (models.length === 0) {
                        tbody.innerHTML = '<tr><td colspan="4" class="loading">No data yet</td></tr>';
                    } else {
                        tbody.innerHTML = models.map(m => `
                            <tr>
                                <td>${m.model}</td>
                                <td>${m.requests.toLocaleString()}</td>
                                <td>${m.tokens.toLocaleString()}</td>
                                <td class="cost">$${m.cost.toFixed(4)}</td>
                            </tr>
                        `).join('');
                    }
                } catch (e) {
                    console.error('Error loading data:', e);
                }
            }
            
            loadData();
            setInterval(loadData, 30000); // Refresh every 30s
        </script>
    </body>
    </html>
    """


@app.get("/api/summary")
async def get_summary(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get summary statistics."""
    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None
    return db.get_summary(start, end)


@app.get("/api/costs/by-model")
async def get_costs_by_model(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get costs grouped by model."""
    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None
    return db.get_costs_by_model(start, end)


@app.get("/api/costs/by-provider")
async def get_costs_by_provider(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get costs grouped by provider."""
    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None
    return db.get_costs_by_provider(start, end)


@app.get("/api/costs/by-tag")
async def get_costs_by_tag(
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
):
    """Get costs grouped by tag."""
    start = date.fromisoformat(start_date) if start_date else None
    end = date.fromisoformat(end_date) if end_date else None
    return db.get_costs_by_tag(start, end)


@app.get("/api/costs/daily")
async def get_daily_costs(days: int = 30):
    """Get daily cost breakdown."""
    return db.get_daily_costs(days)


@app.get("/api/requests")
async def get_requests(
    limit: int = Query(default=100, le=1000),
    model: Optional[str] = None,
    provider: Optional[str] = None
):
    """Get recent requests."""
    requests = db.get_requests(model=model, provider=provider, limit=limit)
    return [r.to_dict() for r in requests]


@app.get("/api/budget")
async def get_budget():
    """Get budget status."""
    budget = db.get_budget()
    if not budget:
        return {"configured": False}
    return {
        "configured": True,
        "monthly_limit": budget.monthly_limit,
        "current_spend": budget.current_spend,
        "remaining": budget.remaining(),
        "percentage_used": budget.percentage_used(),
        "alert_threshold": budget.alert_threshold,
        "over_threshold": budget.is_over_threshold(),
        "over_limit": budget.is_over_limit(),
    }


@app.post("/api/budget")
async def set_budget(request: BudgetRequest):
    """Set budget."""
    db.set_budget(request.monthly_limit, request.alert_threshold)
    return {"status": "ok"}


@app.post("/api/track")
async def track(request: TrackRequest):
    """Manual tracking endpoint."""
    from .tracker import track_request
    
    req = track_request(
        provider=Provider(request.provider),
        model=request.model,
        input_tokens=request.input_tokens,
        output_tokens=request.output_tokens,
        tags=request.tags,
        latency_ms=request.latency_ms,
        success=request.success,
        error=request.error,
    )
    return {"status": "ok", "id": req.id, "cost": req.cost}


@app.get("/api/recommendations")
async def get_recommendations():
    """Get cost optimization recommendations."""
    summary = db.get_summary()
    by_model = db.get_costs_by_model()
    
    recommendations = []
    
    # Check for expensive models that could be downgraded
    expensive_models = ["gpt-4", "gpt-4-turbo", "claude-3-opus"]
    for item in by_model:
        model_lower = item["model"].lower()
        for exp in expensive_models:
            if exp in model_lower and item["cost"] > 10:
                recommendations.append({
                    "type": "model_downgrade",
                    "title": f"Consider using a cheaper model for '{item['model']}'",
                    "description": f"You've spent ${item['cost']:.2f} on {item['model']}. For many use cases, gpt-4o-mini or claude-3-haiku work just as well at 10-50x lower cost.",
                    "estimated_savings": f"${item['cost'] * 0.7:.2f}/month",
                    "priority": "high" if item["cost"] > 50 else "medium",
                })
    
    # Check for high request volume
    if summary["total_requests"] > 1000:
        recommendations.append({
            "type": "batching",
            "title": "Consider batching similar requests",
            "description": f"With {summary['total_requests']} requests, you might benefit from batching similar prompts together.",
            "estimated_savings": "10-20% reduction in costs",
            "priority": "medium",
        })
    
    return recommendations
