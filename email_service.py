import logging


def email_health_check() -> bool:
    logging.getLogger("uvicorn.error").info("200: OK")
    return True


def send_email(to: str, subject: str, body: str) -> None:
    logging.getLogger("uvicorn.error").info("To %s | %s | %s", to, subject, body)
