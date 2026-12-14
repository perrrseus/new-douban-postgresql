import os
from typing import Annotated

import psycopg
from dotenv import load_dotenv
from fastapi import Depends, HTTPException
from psycopg.rows import dict_row

load_dotenv()


def connection():
    url = os.environ.get("DATABASE_URL")
    if not url:
        raise HTTPException(503, "DATABASE_URL 未配置")
    with psycopg.connect(url, autocommit=True, row_factory=dict_row, connect_timeout=5) as conn:
        yield conn


DB = Annotated[psycopg.Connection, Depends(connection)]


def found(row, detail="记录不存在"):
    if row is None:
        raise HTTPException(404, detail)
    return row
