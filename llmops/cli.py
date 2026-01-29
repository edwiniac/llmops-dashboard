#!/usr/bin/env python3
"""CLI for LLMOps Dashboard."""

from datetime import datetime, date, timedelta

import click
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from .database import Database
from .models import Provider

console = Console()


@click.group()
@click.version_option(version="0.1.0")
def cli():
    """📊 LLMOps Dashboard - Track and optimize LLM spending."""
    pass


@cli.command()
def init():
    """Initialize the database."""
    db = Database()
    console.print("[green]✓ Database initialized[/green]")
    console.print(f"[dim]Location: {db.db_path}[/dim]")


@cli.command()
def status():
    """Show current month summary."""
    db = Database()
    summary = db.get_summary()
    budget = db.get_budget()
    
    console.print(Panel.fit("[bold blue]📊 LLMOps Summary[/bold blue]", border_style="blue"))
    
    # Main stats
    table = Table(show_header=False, box=None)
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="bold")
    
    table.add_row("Total Spend (MTD)", f"${summary['total_cost']:.2f}")
    table.add_row("Total Requests", f"{summary['total_requests']:,}")
    table.add_row("Total Tokens", f"{summary['total_tokens']:,}")
    
    if summary['total_requests'] > 0:
        avg_cost = summary['total_cost'] / summary['total_requests']
        table.add_row("Avg Cost/Request", f"${avg_cost:.4f}")
    
    if summary['avg_latency_ms']:
        table.add_row("Avg Latency", f"{summary['avg_latency_ms']:.0f}ms")
    
    if summary['error_count'] > 0:
        table.add_row("Errors", f"[red]{summary['error_count']}[/red]")
    
    console.print(table)
    
    # Budget status
    if budget:
        console.print()
        pct = budget.percentage_used()
        remaining = budget.remaining()
        
        if pct >= 100:
            status_style = "red bold"
            status_icon = "🚨"
        elif pct >= 80:
            status_style = "yellow"
            status_icon = "⚠️"
        else:
            status_style = "green"
            status_icon = "✓"
        
        console.print(f"{status_icon} Budget: [{status_style}]${budget.current_spend:.2f}[/{status_style}] / ${budget.monthly_limit:.2f} ({pct:.1f}%)")
        console.print(f"[dim]Remaining: ${remaining:.2f}[/dim]")


@cli.command()
@click.option("--by", type=click.Choice(["model", "provider", "tag", "day"]), default="model", help="Group by")
@click.option("--days", "-d", default=30, help="Number of days to look back")
def costs(by, days):
    """Show cost breakdown."""
    db = Database()
    start_date = date.today() - timedelta(days=days)
    
    if by == "model":
        data = db.get_costs_by_model(start_date=start_date)
        title = "Costs by Model"
        key_col = "Model"
        key_field = "model"
    elif by == "provider":
        data = db.get_costs_by_provider(start_date=start_date)
        title = "Costs by Provider"
        key_col = "Provider"
        key_field = "provider"
    elif by == "tag":
        data = db.get_costs_by_tag(start_date=start_date)
        title = "Costs by Tag"
        key_col = "Tag"
        key_field = "tag"
    else:  # day
        data = db.get_daily_costs(days=days)
        title = "Daily Costs"
        key_col = "Date"
        key_field = "date"
    
    if not data:
        console.print("[dim]No data found for this period.[/dim]")
        return
    
    table = Table(title=f"{title} (Last {days} days)")
    table.add_column(key_col, style="cyan")
    table.add_column("Requests", justify="right")
    
    if by != "day":
        table.add_column("Tokens", justify="right")
    
    table.add_column("Cost", justify="right", style="green")
    
    total_cost = 0
    for row in data:
        cost = row.get("cost", 0)
        total_cost += cost
        
        if by != "day":
            table.add_row(
                str(row[key_field]),
                f"{row.get('requests', 0):,}",
                f"{row.get('tokens', 0):,}",
                f"${cost:.4f}"
            )
        else:
            table.add_row(
                str(row[key_field]),
                f"{row.get('requests', 0):,}",
                f"${cost:.4f}"
            )
    
    console.print(table)
    console.print(f"\n[bold]Total: ${total_cost:.2f}[/bold]")


@cli.command()
@click.option("--limit", "-n", default=20, help="Number of requests to show")
@click.option("--model", "-m", help="Filter by model")
@click.option("--provider", "-p", help="Filter by provider")
def logs(limit, model, provider):
    """View recent requests."""
    db = Database()
    
    requests = db.get_requests(
        model=model,
        provider=provider,
        limit=limit
    )
    
    if not requests:
        console.print("[dim]No requests found.[/dim]")
        return
    
    table = Table(title=f"Recent Requests (Last {len(requests)})")
    table.add_column("Time", style="dim")
    table.add_column("Provider")
    table.add_column("Model", style="cyan")
    table.add_column("Tokens", justify="right")
    table.add_column("Cost", justify="right", style="green")
    table.add_column("Latency", justify="right")
    table.add_column("Status")
    
    for req in requests:
        status = "[green]✓[/green]" if req.success else f"[red]✗[/red]"
        latency = f"{req.latency_ms}ms" if req.latency_ms else "-"
        
        table.add_row(
            req.timestamp.strftime("%H:%M:%S"),
            req.provider.value,
            req.model[:20],
            f"{req.total_tokens:,}",
            f"${req.cost:.4f}",
            latency,
            status,
        )
    
    console.print(table)


@cli.group()
def config():
    """Configuration commands."""
    pass


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key, value):
    """Set a configuration value."""
    db = Database()
    
    if key == "budget":
        try:
            budget_value = float(value)
            db.set_budget(budget_value)
            console.print(f"[green]✓ Monthly budget set to ${budget_value:.2f}[/green]")
        except ValueError:
            console.print("[red]Invalid budget value. Please enter a number.[/red]")
    elif key == "alert-threshold":
        try:
            threshold = float(value) / 100 if float(value) > 1 else float(value)
            budget = db.get_budget()
            if budget:
                db.set_budget(budget.monthly_limit, threshold)
                console.print(f"[green]✓ Alert threshold set to {threshold*100:.0f}%[/green]")
            else:
                console.print("[yellow]Set a budget first: llmops config set budget <amount>[/yellow]")
        except ValueError:
            console.print("[red]Invalid threshold value.[/red]")
    else:
        console.print(f"[yellow]Unknown config key: {key}[/yellow]")
        console.print("[dim]Available keys: budget, alert-threshold[/dim]")


@config.command("show")
def config_show():
    """Show current configuration."""
    db = Database()
    budget = db.get_budget()
    
    console.print("[bold]Current Configuration[/bold]\n")
    
    if budget:
        console.print(f"Monthly Budget: ${budget.monthly_limit:.2f}")
        console.print(f"Alert Threshold: {budget.alert_threshold*100:.0f}%")
        console.print(f"Hard Limit: {'Yes' if budget.hard_limit else 'No'}")
    else:
        console.print("[dim]No budget configured[/dim]")
    
    console.print(f"\nDatabase: {db.db_path}")


@cli.command()
def reset():
    """Reset all data (use with caution!)."""
    if click.confirm("This will delete ALL tracking data. Are you sure?"):
        db = Database()
        db.reset()
        console.print("[green]✓ All data has been reset[/green]")


@cli.command()
@click.option("--port", "-p", default=8000, help="Port to run on")
@click.option("--host", "-h", default="127.0.0.1", help="Host to bind to")
def serve(port, host):
    """Start the web dashboard."""
    try:
        import uvicorn
        from .api import app
        
        console.print(f"[bold blue]📊 LLMOps Dashboard[/bold blue]")
        console.print(f"Starting server at http://{host}:{port}")
        console.print("[dim]Press Ctrl+C to stop[/dim]\n")
        
        uvicorn.run(app, host=host, port=port, log_level="info")
    except ImportError:
        console.print("[red]Error: uvicorn and fastapi required for web dashboard[/red]")
        console.print("[dim]Install with: pip install uvicorn fastapi[/dim]")


@cli.command()
@click.option("--format", "-f", type=click.Choice(["csv", "json"]), default="csv", help="Export format")
@click.option("--output", "-o", default="llmops_export", help="Output filename (without extension)")
@click.option("--days", "-d", default=30, help="Days to export")
def export(format, output, days):
    """Export data to file."""
    import json as json_module
    import csv
    
    db = Database()
    start_date = datetime.now() - timedelta(days=days)
    requests = db.get_requests(start_date=start_date, limit=100000)
    
    if not requests:
        console.print("[dim]No data to export[/dim]")
        return
    
    filename = f"{output}.{format}"
    
    if format == "json":
        with open(filename, "w") as f:
            json_module.dump([r.to_dict() for r in requests], f, indent=2, default=str)
    else:  # csv
        with open(filename, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=[
                "timestamp", "provider", "model", "input_tokens", "output_tokens",
                "total_tokens", "cost", "latency_ms", "success", "tags"
            ])
            writer.writeheader()
            for r in requests:
                writer.writerow({
                    "timestamp": r.timestamp.isoformat(),
                    "provider": r.provider.value,
                    "model": r.model,
                    "input_tokens": r.input_tokens,
                    "output_tokens": r.output_tokens,
                    "total_tokens": r.total_tokens,
                    "cost": r.cost,
                    "latency_ms": r.latency_ms,
                    "success": r.success,
                    "tags": ",".join(r.tags),
                })
    
    console.print(f"[green]✓ Exported {len(requests)} requests to {filename}[/green]")


def main():
    """Main entry point."""
    cli()


if __name__ == "__main__":
    main()
