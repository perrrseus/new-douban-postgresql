import logging
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg import DataError, IntegrityError, OperationalError

from app import auth, community, movies

STATIC = Path(__file__).resolve().parent.parent / "frontend"
logger = logging.getLogger(__name__)


def create_app():
    app = FastAPI(title="新豆瓣")
    app.state.sessions = auth.Sessions()
    for router in (auth.router, movies.router, community.router):
        app.include_router(router, prefix="/api")

    @app.middleware("http")
    async def protect_mutations(request: Request, call_next):
        origin = request.headers.get("origin")
        if (request.method in {"POST", "PUT", "DELETE", "PATCH"} and origin
                and origin != f"{request.url.scheme}://{request.url.netloc}"):
            return JSONResponse({"detail": "请求来源不匹配"}, status_code=403)
        return await call_next(request)

    @app.exception_handler(IntegrityError)
    async def integrity_error(request: Request, exc: IntegrityError):
        messages = {
            "uq_app_user_username": "用户名已注册",
            "pk_rating": "你已评分，请修改现有评分",
            "uq_review_user_movie": "你已发表短评，请修改原短评",
            "pk_list_item": "该电影已收录",
            "pk_follow": "已经关注该用户",
            "pk_review_like": "已经点赞",
            "ck_follow_no_self": "不能关注自己",
            "ck_review_like_no_self": "不能给自己的短评点赞",
        }
        detail = messages.get(exc.diag.constraint_name)
        if exc.sqlstate == "23505":
            return JSONResponse({"detail": detail or "记录已存在"}, status_code=409)
        if exc.sqlstate == "23503":
            return JSONResponse({"detail": "关联记录不存在或仍被引用"}, status_code=404)
        return JSONResponse({"detail": detail or "输入不满足数据约束"}, status_code=422)

    @app.exception_handler(DataError)
    async def invalid_value(request: Request, exc: DataError):
        return JSONResponse({"detail": "输入超出数据库字段的有效范围"}, status_code=422)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, exc: RequestValidationError):
        errors = [{"loc": item["loc"], "msg": item["msg"]} for item in exc.errors()]
        return JSONResponse({"detail": errors}, status_code=422)

    @app.exception_handler(OperationalError)
    async def database_unavailable(request: Request, exc: OperationalError):
        logger.warning("PostgreSQL operation unavailable")
        return JSONResponse({"detail": "暂时无法连接 PostgreSQL"}, status_code=503)

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC, check_dir=False), name="static")
    return app


app = create_app()
