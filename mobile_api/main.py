"""
Mobile API — FastAPI backend for workshop operator terminals.

Provides three route groups:
  - /operators — list available operators
  - /tasks     — list tasks for a specific operator
  - /facts     — record operation completion facts

Run with:
    uvicorn mobile_api.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from mobile_api.routes import operators, tasks, facts


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Workshop Mobile API",
        description="Backend for operator terminals in machining workshop",
        version="1.0.0",
    )

    # Enable CORS for React Native / mobile clients
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # In production, specify actual origins
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Include route modules
    app.include_router(operators.router)
    app.include_router(tasks.router)
    app.include_router(facts.router)

    @app.get("/")
    def root():
        return {
            "message": "Workshop Mobile API",
            "version": "1.0.0",
            "endpoints": ["/operators", "/tasks", "/facts"],
        }

    return app


# Application instance for uvicorn
app = create_app()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
