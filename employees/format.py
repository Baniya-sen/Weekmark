from email_service import render_email_html, set_password_link


def invite_employee_email(emp_name: str, org_name: str) -> tuple[str, str, str]:
    link = set_password_link()
    subject = f"You’re invited to {org_name} on Weekmark"
    text_body = (
        f"Hi {emp_name},\n\n"
        f"You’ve been invited to join {org_name} on Weekmark. Set your password here:\n"
        f"{link}\n\n"
        "Or paste this code: {token}"
    )
    html_body = render_email_html(
        title=f"Join {org_name}",
        intro=f"Hi {emp_name}, you’ve been invited to log your weekly hours and get sign-off on Weekmark.",
        cta_label="Accept invite & set password",
        cta_url=link,
        footer="Ask your organization admin if this invite expires.",
    )
    return subject, text_body, html_body
