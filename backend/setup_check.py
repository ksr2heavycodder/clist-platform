"""
setup_check.py – CList Setup Verification Script
=================================================
Run this BEFORE starting the backend to verify everything is configured.

Usage:
    cd backend
    python setup_check.py
"""

import sys
import os

# Add backend to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rich.console import Console
from rich.table import Table
from rich.panel import Panel

console = Console()


def check_imports():
    """Verify all required packages are installed."""
    console.print("\n[bold]📦 Checking Python packages...[/bold]")
    packages = {
        "fastapi": "FastAPI (web framework)",
        "uvicorn": "Uvicorn (ASGI server)",
        "sqlalchemy": "SQLAlchemy (ORM)",
        "pymysql": "PyMySQL (MySQL driver)",
        "alembic": "Alembic (migrations)",
        "pydantic": "Pydantic (validation)",
        "pydantic_settings": "Pydantic Settings",
        "jose": "python-jose (JWT)",
        "passlib": "passlib (password hashing)",
        "requests": "requests (HTTP client)",
        "pandas": "pandas (data analysis)",
        "numpy": "numpy (numerical)",
        "sklearn": "scikit-learn (ML)",
        "rich": "rich (terminal output)",
    }

    table = Table(show_header=True, header_style="bold cyan")
    table.add_column("Package", style="dim")
    table.add_column("Description")
    table.add_column("Status")

    all_ok = True
    for pkg, desc in packages.items():
        try:
            __import__(pkg)
            table.add_row(pkg, desc, "[green]✅ OK[/green]")
        except ImportError:
            table.add_row(pkg, desc, "[red]❌ MISSING[/red]")
            all_ok = False

    console.print(table)
    return all_ok


def check_env():
    """Verify .env file and required settings."""
    console.print("\n[bold]⚙️  Checking environment configuration...[/bold]")

    env_file = os.path.join(os.path.dirname(__file__), ".env")
    if not os.path.exists(env_file):
        console.print("[red]❌ .env file not found![/red]")
        console.print("[dim]  Run: copy .env.example .env  (then edit it)[/dim]")
        return False

    try:
        from app.config import settings
        table = Table(show_header=True, header_style="bold cyan")
        table.add_column("Setting")
        table.add_column("Value")
        table.add_column("Status")

        checks = [
            ("DB_HOST", settings.DB_HOST, True),
            ("DB_PORT", str(settings.DB_PORT), True),
            ("DB_USER", settings.DB_USER, True),
            ("DB_NAME", settings.DB_NAME, True),
            ("DB_PASSWORD", "***" if settings.DB_PASSWORD else "NOT SET", bool(settings.DB_PASSWORD)),
            ("SECRET_KEY", f"{'*' * 10} ({len(settings.SECRET_KEY)} chars)", len(settings.SECRET_KEY) >= 32),
        ]

        all_ok = True
        for name, val, ok in checks:
            status = "[green]✅ OK[/green]" if ok else "[red]❌ FIX THIS[/red]"
            table.add_row(name, val, status)
            if not ok:
                all_ok = False

        console.print(table)
        return all_ok
    except Exception as e:
        console.print(f"[red]❌ Failed to load config: {e}[/red]")
        return False


def check_database():
    """Test MySQL connectivity."""
    console.print("\n[bold]🗄️  Checking MySQL connection...[/bold]")
    try:
        from app.database import test_connection, engine
        from app.config import settings
        console.print(
            f"[dim]Connecting to:[/dim] "
            f"[yellow]{settings.DB_HOST}:{settings.DB_PORT}/{settings.DB_NAME}[/yellow]"
        )
        if test_connection():
            console.print("[green]✅ MySQL connected successfully![/green]")
            return True
        else:
            console.print("[red]❌ MySQL connection failed![/red]")
            console.print("[dim]Troubleshooting:[/dim]")
            console.print("[dim]  1. Is MySQL running? (mysql --version)[/dim]")
            console.print("[dim]  2. Is DB_PASSWORD correct in .env?[/dim]")
            console.print(f"[dim]  3. Does database '{settings.DB_NAME}' exist?[/dim]")
            console.print(f"[dim]     Run: CREATE DATABASE {settings.DB_NAME};[/dim]")
            return False
    except Exception as e:
        console.print(f"[red]❌ Error: {e}[/red]")
        return False


def check_tables():
    """Verify SQLAlchemy models are properly defined."""
    console.print("\n[bold]📋 Checking SQLAlchemy models...[/bold]")
    try:
        from app.database import Base
        import app.models  # noqa

        tables = list(Base.metadata.tables.keys())
        console.print(f"[green]✅ {len(tables)} tables registered:[/green]")
        for t in sorted(tables):
            console.print(f"   [dim]•[/dim] {t}")
        return True
    except Exception as e:
        console.print(f"[red]❌ Model loading error: {e}[/red]")
        return False


if __name__ == "__main__":
    console.print(Panel(
        "[bold cyan]CList – Setup Verification[/bold cyan]\n"
        "[dim]Checking all components before starting the server...[/dim]",
        expand=False,
    ))

    results = {
        "packages": check_imports(),
        "environment": check_env(),
        "database": check_database(),
        "models": check_tables(),
    }

    console.print("\n" + "─" * 50)
    all_passed = all(results.values())

    if all_passed:
        console.print(Panel(
            "[bold green]✅ All checks passed![/bold green]\n\n"
            "Start the backend with:\n"
            "[bold yellow]  uvicorn app.main:app --reload[/bold yellow]\n\n"
            "Then open: [bold]http://localhost:8000/docs[/bold]",
            title="Ready to Launch!",
            border_style="green",
        ))
    else:
        failed = [k for k, v in results.items() if not v]
        console.print(Panel(
            f"[bold red]❌ Some checks failed: {', '.join(failed)}[/bold red]\n\n"
            "Fix the issues above, then run this script again.",
            title="Setup Incomplete",
            border_style="red",
        ))
        sys.exit(1)

