import logging

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from auth.dependencies import Current_User_Optional
from auth.router import router as auth_router
from config import get_configs
from employees.router import router as emp_router
from logging_config import setup_logging
from metrics import metrics_middleware
from metrics import router as metrics_router
from organizations.router import router as org_router

setup_logging()
configs = get_configs()
routes = configs.routes

app = FastAPI(title="Weekmark")
app.middleware("http")(metrics_middleware)
app.include_router(auth_router)
app.include_router(org_router)
app.include_router(emp_router)
app.include_router(metrics_router)
app.mount("/assets", StaticFiles(directory="frontend/dist/assets"), name="assets")


logger = logging.getLogger(__name__)


@app.exception_handler(404)
def not_found_handler(request: Request, exc):
    if "text/html" in request.headers.get("accept", ""):
        return FileResponse("frontend/dist/index.html", status_code=404)
    return JSONResponse(
        status_code=404, content={"detail": getattr(exc, "detail", "Not Found")}
    )


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception):
    logger.error(f"Unhandled error {request}", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong"})


@app.get("/app-config")
def app_config():
    return routes.model_dump()


@app.get(routes.page_home)
def index_page(user: Current_User_Optional):
    if not user:
        return RedirectResponse(routes.page_signin, status_code=303)
    return FileResponse("frontend/dist/index.html")
