"""逐请求 SQL 计数（判分契约 TASK.md §6）。

X-Stockloop-Queries: 本请求执行的 SQL 条数（含中间件内部的查询，本应用无认证查询）。
X-Stockloop-Sql:     本请求 SQL 语句的 JSON 数组（单行 ASCII 转义）。
为什么用 force_debug_cursor：DEBUG=False 的生产形态下也要能计数；
Django 没有 FORCE_DEBUG_CURSOR 设置，只能在请求线程的连接上显式打开。
"""
import json

from django.db import connection


def _normalize(sql):
    return " ".join(sql.split())


class QueryCountMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        connection.force_debug_cursor = True
        connection.queries_log.clear()
        response = self.get_response(request)
        queries = [_normalize(q["sql"]) for q in connection.queries_log]
        response["X-Stockloop-Queries"] = str(len(queries))
        response["X-Stockloop-Sql"] = json.dumps(queries)
        return response
