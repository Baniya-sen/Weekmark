from config import TokenPurpose
from email_service import render_email_html, set_password_link


def request_code_email(kind: str) -> tuple[str, str, str]:
    link = set_password_link()
    is_org = kind == TokenPurpose.verify_org
    subject = "Set your Weekmark password"
    intro = (
        "Use the link or code below to verify your organization and set your password."
        if is_org
        else "Use the link or code below to set your Weekmark password."
    )
    text_body = (
        f"{intro}\n"
        f"{link}\n\n"
        "Or paste this code: {token}"
    )
    html_body = render_email_html(
        title="Set your password",
        intro=intro,
        cta_label="Set password",
        cta_url=link,
        footer="This link expires in 24 hours.",
    )
    return subject, text_body, html_body
