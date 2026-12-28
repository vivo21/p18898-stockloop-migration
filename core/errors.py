"""统一业务错误体（TASK.md §5.1）。"""

ERROR_DETAILS = {
    "sku_not_found": "商品不存在",
    "warehouse_not_found": "仓库不存在",
    "reservation_not_found": "预留不存在",
    "idem_conflict": "幂等键已被不同请求使用",
    "already_released": "预留已释放",
    "already_picked": "预留已出库",
    "insufficient_stock": "库存不足",
}


class ApiError(Exception):
    def __init__(self, status, code, detail=None, **extra):
        super().__init__(code)
        self.status = status
        self.code = code
        self.detail = detail if detail is not None else ERROR_DETAILS.get(code)
        self.extra = extra

    def body(self):
        data = {"error": self.code}
        if self.detail is not None:
            data["detail"] = self.detail
        data.update(self.extra)
        return data
