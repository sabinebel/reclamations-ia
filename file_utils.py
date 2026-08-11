"""
file_utils.py — Extraction de texte à partir de fichiers uploadés (TXT, PDF).
"""

EXTENSIONS_AUTORISEES = {"txt", "pdf"}
TAILLE_MAX_OCTETS = 5 * 1024 * 1024  # 5 Mo


class FichierInvalide(Exception):
    """Levée lorsque le fichier uploadé ne peut pas être lu ou ne contient pas de texte exploitable."""


def extension_autorisee(nom_fichier: str) -> bool:
    return "." in nom_fichier and nom_fichier.rsplit(".", 1)[1].lower() in EXTENSIONS_AUTORISEES


def extraire_texte(fichier_werkzeug) -> str:
    """
    Extrait le texte d'un fichier TXT ou PDF uploadé (objet FileStorage de Flask).
    Lève FichierInvalide avec un message explicite en cas de problème.
    """
    nom = fichier_werkzeug.filename or ""
    if not nom or not extension_autorisee(nom):
        raise FichierInvalide("Format de fichier non pris en charge. Formats acceptés : .txt, .pdf")

    contenu = fichier_werkzeug.read()
    if not contenu:
        raise FichierInvalide("Le fichier envoyé est vide.")
    if len(contenu) > TAILLE_MAX_OCTETS:
        raise FichierInvalide("Le fichier dépasse la taille maximale autorisée (5 Mo).")

    extension = nom.rsplit(".", 1)[1].lower()

    if extension == "txt":
        for encodage in ("utf-8", "latin-1", "cp1252"):
            try:
                texte = contenu.decode(encodage)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise FichierInvalide("Impossible de décoder ce fichier texte (encodage non reconnu).")

    elif extension == "pdf":
        try:
            from pypdf import PdfReader
            import io

            lecteur = PdfReader(io.BytesIO(contenu))
            if len(lecteur.pages) == 0:
                raise FichierInvalide("Le PDF ne contient aucune page.")
            texte = "\n".join(page.extract_text() or "" for page in lecteur.pages)
        except FichierInvalide:
            raise
        except Exception as exc:
            raise FichierInvalide(
                "Impossible d'extraire le texte de ce PDF. Le fichier est peut-être "
                "corrompu, protégé, ou constitué d'images scannées sans couche texte "
                f"(OCR non pris en charge par cette version). Détail technique : {exc}"
            ) from exc
    else:
        raise FichierInvalide("Format de fichier non pris en charge.")

    if not texte.strip():
        raise FichierInvalide(
            "Aucun texte exploitable n'a pu être extrait de ce fichier "
            "(PDF probablement scanné sous forme d'image, sans couche texte)."
        )

    return texte.strip()
