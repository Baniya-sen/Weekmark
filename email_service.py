import html
import logging

from config import get_configs

logger = logging.getLogger("uvicorn.error")


def email_health_check() -> bool:
    logger.info("200: OK")
    return True


def set_password_link(token: str = "{token}") -> str:
    configs = get_configs()
    base = configs.app_base_url.rstrip("/")
    path = configs.routes.page_set_password
    return f"{base}{path}?token={token}"


def render_email_html(
    *,
    title: str,
    intro: str,
    cta_label: str,
    cta_url: str,
    code_text: str = "{token}",
    footer: str = "If you didn’t expect this email, you can safely ignore it.",
) -> str:
    safe_title = html.escape(title)
    safe_intro = html.escape(intro)
    safe_cta = html.escape(cta_label)
    safe_footer = html.escape(footer)

    return f"""<!doctype html>
                <html lang="en">
                <body style="margin:0;padding:32px 16px;background:#000000;color:#f7f3ef;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',sans-serif;">
                  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:480px;margin:0 auto;background:#0d0c0b;border:1px solid #33302d;border-radius:14px;padding:32px;">
                    <tr>
                      <td>
                        <div style="font-size:14px;font-weight:700;color:#ff7a1a;letter-spacing:0.04em;text-transform:uppercase;margin-bottom:12px;">Weekmark</div>
                        <h1 style="margin:0 0 10px;font-size:24px;line-height:1.2;color:#f7f3ef;">{safe_title}</h1>
                        <p style="margin:0 0 24px;font-size:15px;line-height:1.55;color:#a8a09a;">{safe_intro}</p>
                        <a href="{cta_url}" style="display:inline-block;padding:13px 22px;background:#ff7a1a;color:#000000;text-decoration:none;font-weight:700;border-radius:10px;font-size:15px;">{safe_cta}</a>
                        <div style="margin:24px 0 0;padding:14px;background:#121110;border:1px solid #33302d;border-radius:10px;">
                          <div style="font-size:12px;color:#a8a09a;margin-bottom:6px;">Or paste this verification code:</div>
                          <code style="font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:13px;color:#f7f3ef;word-break:break-all;">{code_text}</code>
                        </div>
                        <p style="margin:24px 0 0;font-size:12px;line-height:1.5;color:#a8a09a;">{safe_footer}</p>
                      </td>
                    </tr>
                  </table>
                </body>
                </html>"""


def send_email(
    to: str,
    subject: str,
    body: str,
    idempotency_key: str | None = None,
    html_body: str | None = None,
) -> None:
    """For now its doing nothing, we'll add service later"""
    # TODO: email service
    logger.warning("To %s | %s | %s", to, subject, body)
    print(body)
