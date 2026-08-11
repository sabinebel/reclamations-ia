"""
logging_config.py — Configuration du système de journalisation (logs) de l'application.

Deux journaux distincts, avec rotation automatique des fichiers (5 Mo max, 5 fichiers
d'historique conservés, soit 25 Mo max par journal) :

- logs/app.log     : journal applicatif — démarrage, erreurs, exceptions, avertissements.
- logs/access.log  : journal d'accès structuré — une ligne par requête HTTP traitée.

Principe de confidentialité (cohérent avec la section 6.5 du mémoire — protection des
données personnelles) : le texte des e-mails de réclamation n'est JAMAIS écrit dans les
journaux. Seules des métadonnées non sensibles y figurent (longueur du texte, catégorie
prédite, score de confiance, durée de traitement, identifiant utilisateur).
"""
import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

LOGS_DIR = Path(__file__).parent / "logs"
LOGS_DIR.mkdir(exist_ok=True)

FORMAT_APP = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
FORMAT_ACCESS = "%(asctime)s | %(message)s"
DATEFMT = "%Y-%m-%d %H:%M:%S"

_DEJA_CONFIGURE = False


def _handler_rotatif(fichier, format_str, niveau):
    handler = RotatingFileHandler(fichier, maxBytes=5 * 1024 * 1024, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter(format_str, datefmt=DATEFMT))
    handler.setLevel(niveau)
    return handler


def configurer_logging(mode_debug: bool = False):
    """
    Initialise les deux journaux applicatif et d'accès. Idempotent : un appel répété
    (ex. rechargement du serveur en mode debug) ne duplique pas les handlers.
    Retourne (logger_app, logger_access).
    """
    global _DEJA_CONFIGURE

    logger_app = logging.getLogger("app")
    logger_access = logging.getLogger("access")

    if _DEJA_CONFIGURE:
        return logger_app, logger_access

    # --- Journal applicatif : erreurs, exceptions, cycle de vie du serveur ---
    logger_app.setLevel(logging.DEBUG)
    logger_app.addHandler(_handler_rotatif(LOGS_DIR / "app.log", FORMAT_APP, logging.DEBUG))

    console = logging.StreamHandler(sys.stdout)
    console.setFormatter(logging.Formatter(FORMAT_APP, datefmt=DATEFMT))
    console.setLevel(logging.DEBUG if mode_debug else logging.INFO)
    logger_app.addHandler(console)

    # --- Journal d'accès : une ligne structurée par requête HTTP ---
    logger_access.setLevel(logging.INFO)
    logger_access.addHandler(_handler_rotatif(LOGS_DIR / "access.log", FORMAT_ACCESS, logging.INFO))
    logger_access.propagate = False  # ne pas dupliquer les lignes d'accès dans le journal applicatif

    _DEJA_CONFIGURE = True
    logger_app.info("Système de journalisation initialisé (logs/app.log, logs/access.log).")

    return logger_app, logger_access
