"""Jinja2 template rendering."""

from jinja2 import Environment, FileSystemLoader, select_autoescape
from fastapi.responses import HTMLResponse
from fastapi import Request
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parent / "templates"

jinja_env = Environment(
    loader=FileSystemLoader(str(TEMPLATE_DIR)),
    autoescape=select_autoescape(["html"]),
)

# Format cents as dollars
jinja_env.filters["dollars"] = lambda c: f"${c / 100:,.2f}"

# Format plain amounts
jinja_env.filters["money"] = lambda v: f"${v:,.2f}" if v else "$0.00"


def render(request: Request, template_name: str, **context) -> HTMLResponse:
    ctx = dict(context)
    ctx["request"] = request
    template = jinja_env.get_template(template_name)
    return HTMLResponse(template.render(**ctx))
