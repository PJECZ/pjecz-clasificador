"""
OAuth2 para IMAP y SMTP de Google (XOAUTH2)

Google ya no acepta contraseñas (ni contraseñas de aplicación revocadas) para IMAP/SMTP,
por lo que se usa un token OAuth2 por cada buzón (rama).

- credentials.json es el cliente OAuth2 de tipo "Aplicación de escritorio" de Google Cloud
- token-<rama>.json se crea con la orden "autorizar" y guarda el refresh token
"""
import base64
import os

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from imap_tools import MailBox

# Alcance completo de Gmail, requerido por IMAP y SMTP con XOAUTH2
SCOPES = ["https://mail.google.com/"]


def usa_oauth2(config) -> bool:
    """¿La rama está configurada para autenticarse con OAuth2?"""
    return config.autenticacion == "oauth2"


def autorizar(config):
    """Ejecutar el flujo interactivo en el navegador y guardar el token de la rama"""
    flow = InstalledAppFlow.from_client_secrets_file(config.oauth2_credenciales_ruta, SCOPES)
    creds = flow.run_local_server(
        port=0,
        login_hint=config.email_direccion,
        access_type="offline",
        prompt="consent",
        open_browser=True,
    )
    with open(config.oauth2_token_ruta, "w", encoding="utf-8") as archivo:
        archivo.write(creds.to_json())
    os.chmod(config.oauth2_token_ruta, 0o600)
    return creds


def obtener_credenciales(config) -> Credentials:
    """Cargar el token de la rama y refrescarlo si es necesario"""
    if not os.path.exists(config.oauth2_token_ruta):
        raise Exception(f"ERROR: No existe {config.oauth2_token_ruta}. Ejecute: clasificador --rama {config.rama} autorizar")
    creds = Credentials.from_authorized_user_file(config.oauth2_token_ruta, SCOPES)
    if not creds.valid:
        if creds.expired and creds.refresh_token:
            creds.refresh(Request())
            with open(config.oauth2_token_ruta, "w", encoding="utf-8") as archivo:
                archivo.write(creds.to_json())
        else:
            raise Exception(f"ERROR: El token {config.oauth2_token_ruta} no es válido. Ejecute: clasificador --rama {config.rama} autorizar")
    return creds


def imap_mailbox(config) -> MailBox:
    """Entregar un MailBox ya autenticado, con OAuth2 o con contraseña según la configuración"""
    mailbox = MailBox(config.servidor_imap)
    if usa_oauth2(config):
        creds = obtener_credenciales(config)
        return mailbox.xoauth2(config.email_direccion, creds.token)
    return mailbox.login(config.email_direccion, config.email_contrasena)


def smtp_login(server, config):
    """Autenticar una conexión smtplib.SMTP (después de starttls), con OAuth2 o con contraseña"""
    if usa_oauth2(config):
        creds = obtener_credenciales(config)
        cadena = f"user={config.email_direccion}\1auth=Bearer {creds.token}\1\1"
        codigo, respuesta = server.docmd("AUTH", "XOAUTH2 " + base64.b64encode(cadena.encode()).decode())
        if codigo != 235:
            raise Exception(f"ERROR: SMTP XOAUTH2 rechazado ({codigo}): {respuesta}")
    else:
        server.login(config.email_direccion, config.email_contrasena)
