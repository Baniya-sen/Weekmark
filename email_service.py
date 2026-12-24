import logging


def send_email(to: str, subject: str, body: str) -> None:
    logging.getLogger("uvicorn.error").info("To %s | %s | %s", to, subject, body)
