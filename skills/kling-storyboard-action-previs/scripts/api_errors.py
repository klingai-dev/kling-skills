"""Only structured error codes are used. Never print remote response text."""
class BalanceError(ValueError):
    def __init__(self, message="可灵余额或资源包不足。", code="1102"):
        super().__init__(message)
        self.code = str(code)


class ApiRejected(ValueError):
    """The service returned a definite rejection (HTTP 4xx or non-zero business code)."""


def check(obj):
    if isinstance(obj, dict) and str(obj.get("code")) in ("1101", "1102"):
        raise BalanceError("可灵余额或资源包不足。", obj["code"])


def guidance(code="1102"):
    return {
        "status": "insufficient_balance",
        "code": str(code),
        "generation_retried": False,
        "message": "可灵余额或资源包不足。请前往可灵开放平台，优先查看试用套餐，其次购买适用的资源包。购买后先查询原单与账单，再重新预览确认；不会自动重提。",
        "open_platform": "https://klingai.com/dev/pricing",
    }
