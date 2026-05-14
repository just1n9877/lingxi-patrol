from email.message import EmailMessage
import smtplib

from app.config import settings


class MailConfigError(RuntimeError):
    pass


def _require_mail_settings() -> None:
    if not settings.smtp_host or not settings.smtp_from_email:
        raise MailConfigError("邮件服务未配置，请设置 SMTP_HOST 和 SMTP_FROM_EMAIL")


def send_password_reset_email(to_email: str, reset_url: str) -> None:
    _require_mail_settings()

    message = EmailMessage()
    message["Subject"] = "灵犀巡防密码重置"
    message["From"] = settings.smtp_from_email
    message["To"] = to_email
    message.set_content(
        "\n".join(
            [
                "您好，",
                "",
                "请打开下面的链接重置灵犀巡防账号密码。链接 30 分钟内有效。",
                reset_url,
                "",
                "如果不是您本人操作，请忽略此邮件。",
            ]
        )
    )

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)
