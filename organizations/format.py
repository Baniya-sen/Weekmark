from email_service import render_email_html, set_password_link


def verify_org_email(org_name: str) -> tuple[str, str, str]:
    link = set_password_link()
    subject = f"Verify {org_name} on Weekmark"
    text_body = (
        f"Welcome to Weekmark! Verify {org_name} and set your admin password:\n"
        f"{link}\n\n"
        "Or paste this code: {token}"
    )
    html_body = render_email_html(
        title=f"Verify {org_name}",
        intro="Your organization is almost ready. Confirm your email and set your admin password to get started.",
        cta_label="Verify & set password",
        cta_url=link,
        footer="This verification link expires in 24 hours.",
    )
    return subject, text_body, html_body
