import logging
from fastapi import FastAPI, Request, status, Cookie
from fastapi.responses import FileResponse, RedirectResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from config import get_configs
from postgres import create_all_tables
from auth.router import router as auth_router
from organizations.router import router as org_router

# Import to register these tables
from organizations import models as org_models
from employees import models as employee_models
from auth import models as auth_models
from jobs import models as job_models

create_all_tables()

configs = get_configs()
routes = configs.routes

app = FastAPI()
app.include_router(auth_router)
app.include_router(org_router)
app.mount("/assets", StaticFiles(directory="frontend/dist/assets"), name="assets")


logger = logging.getLogger(__name__)


@app.exception_handler(404)
def not_found_handler(request: Request, exc):
    if "text/html" in request.headers.get("accept", ""):
        return FileResponse("frontend/dist/index.html", status_code=404)
    return JSONResponse(status_code=404, content={"detail": getattr(exc, "detail", "Not Found")})


@app.exception_handler(Exception)
def unexpected_error(request: Request, exc: Exception):
    logger.error(f"Unhandled error {request}", exc_info=exc)
    return JSONResponse(status_code=500, content={"detail": "Something went wrong"})


@app.get("/app-config")
def app_config():
    return routes.model_dump()


@app.get(routes.page_home)
def index_page(user_session: str | None = Cookie(default=None)):
    if not user_session:
        return RedirectResponse(routes.page_signin, status_code=303)
    return FileResponse("frontend/dist/index.html")


@app.get(routes.page_signin)
def signin_page(user_session: str | None = Cookie(default=None)):
    if user_session:
        return RedirectResponse(routes.page_home, status_code=303)
    return FileResponse("frontend/dist/index.html")


@app.get(routes.page_signup)
def signup_page():
    return FileResponse("frontend/dist/index.html")
