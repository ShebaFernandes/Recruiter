"""Gmail SMTP with verified TLS and explicit LOGIN challenge-response."""

import smtplib
import ssl

import certifi
from django.core.mail.backends.smtp import EmailBackend as SMTPBackend
from django.utils.functional import cached_property


class LoginSMTP(smtplib.SMTP):
    def login(self, user, password, *, initial_response_ok=True):
        self.user, self.password = user, password
        return self.auth("LOGIN", self.auth_login, initial_response_ok=False)


class LoginSMTPSSL(smtplib.SMTP_SSL):
    def login(self, user, password, *, initial_response_ok=True):
        self.user, self.password = user, password
        return self.auth("LOGIN", self.auth_login, initial_response_ok=False)


class EmailBackend(SMTPBackend):
    @property
    def connection_class(self):
        return LoginSMTPSSL if self.use_ssl else LoginSMTP

    @cached_property
    def ssl_context(self):
        context = ssl.create_default_context(cafile=certifi.where())
        if self.ssl_certfile or self.ssl_keyfile:
            context.load_cert_chain(self.ssl_certfile, self.ssl_keyfile)
        return context
