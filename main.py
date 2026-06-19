import logging
import os
import sys
from dataclasses import dataclass
from typing import Any

import requests
from dotenv import load_dotenv
from requests import RequestException
from supabase import Client, create_client


CONTACTS_TABLE = "contatos"
MAX_CONTACTS = 3
HTTP_TIMEOUT_SECONDS = 15


@dataclass(frozen=True)
class Settings:
    supabase_url: str
    supabase_key: str
    zapi_instance_id: str
    zapi_token: str
    zapi_client_token: str


def setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )


def get_required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"Variavel de ambiente obrigatoria ausente: {name}")
    return value.strip()


def load_settings() -> Settings:
    load_dotenv()

    return Settings(
        supabase_url=get_required_env("SUPABASE_URL"),
        supabase_key=get_required_env("SUPABASE_KEY"),
        zapi_instance_id=get_required_env("ZAPI_INSTANCE_ID"),
        zapi_token=get_required_env("ZAPI_TOKEN"),
        zapi_client_token=get_required_env("ZAPI_CLIENT_TOKEN"),
    )


def create_supabase_client(settings: Settings) -> Client:
    return create_client(settings.supabase_url, settings.supabase_key)


def fetch_contacts(supabase: Client, limit: int = MAX_CONTACTS) -> list[dict[str, Any]]:
    logging.info("Buscando ate %s contatos na tabela '%s'.", limit, CONTACTS_TABLE)

    response = (
        supabase.table(CONTACTS_TABLE)
        .select("id,nome_contato,telefone")
        .limit(limit)
        .execute()
    )

    contacts = response.data or []
    logging.info("%s contato(s) encontrado(s).", len(contacts))
    return contacts


def is_valid_contact(contact: dict[str, Any]) -> bool:
    name = str(contact.get("nome_contato") or "").strip()
    phone = str(contact.get("telefone") or "").strip()

    if not name or not phone:
        logging.warning(
            "Contato ignorado por dados incompletos. id=%s",
            contact.get("id", "sem_id"),
        )
        return False

    if not phone.isdigit():
        logging.warning(
            "Contato ignorado por telefone invalido. id=%s telefone=%s",
            contact.get("id", "sem_id"),
            phone,
        )
        return False

    return True


def build_message(contact_name: str) -> str:
    return f"Olá, {contact_name} tudo bem com você?"


def send_zapi_message(settings: Settings, phone: str, message: str) -> dict[str, Any]:
    url = (
        "https://api.z-api.io/instances/"
        f"{settings.zapi_instance_id}/token/{settings.zapi_token}/send-text"
    )
    headers = {
        "Client-Token": settings.zapi_client_token,
        "Content-Type": "application/json",
    }
    payload = {
        "phone": phone,
        "message": message,
    }

    response = requests.post(
        url,
        json=payload,
        headers=headers,
        timeout=HTTP_TIMEOUT_SECONDS,
    )
    response.raise_for_status()

    try:
        return response.json()
    except ValueError:
        return {"raw_response": response.text}


def process_contacts(settings: Settings, contacts: list[dict[str, Any]]) -> None:
    for contact in contacts:
        if not is_valid_contact(contact):
            continue

        contact_id = contact.get("id", "sem_id")
        name = str(contact["nome_contato"]).strip()
        phone = str(contact["telefone"]).strip()
        message = build_message(name)

        try:
            logging.info("Enviando mensagem para contato id=%s telefone=%s.", contact_id, phone)
            result = send_zapi_message(settings, phone, message)
            logging.info(
                "Mensagem enviada com sucesso. id=%s retorno=%s",
                contact_id,
                result,
            )
        except RequestException as exc:
            logging.error(
                "Erro ao enviar mensagem para contato id=%s telefone=%s: %s",
                contact_id,
                phone,
                exc,
            )
        except Exception as exc:
            logging.exception(
                "Erro inesperado ao processar contato id=%s: %s",
                contact_id,
                exc,
            )


def main() -> int:
    setup_logging()

    try:
        settings = load_settings()
        supabase = create_supabase_client(settings)
        contacts = fetch_contacts(supabase)
        process_contacts(settings, contacts)
        logging.info("Processamento finalizado.")
        return 0
    except ValueError as exc:
        logging.error("Erro de configuracao: %s", exc)
        return 1
    except Exception as exc:
        logging.exception("Erro geral na execucao: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
