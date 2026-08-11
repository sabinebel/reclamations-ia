"""
ml_utils.py — Chargement des artefacts de modélisation et logique de prédiction.

Reproduit exactement la fonction de nettoyage du notebook (section 5.2.2 du mémoire)
afin de garantir que le texte est prétraité de façon identique à l'entraînement.
"""
import re
import pickle
from pathlib import Path

import numpy as np

MODELS_DIR = Path(__file__).parent / "models"

FRENCH_STOPWORDS_EXTRA = {
    "bonjour", "cordialement", "madame", "monsieur", "merci", "salutations",
    "veuillez", "agreer", "expression", "sentiments", "distingues",
    "recevez", "meilleures", "bien", "cher", "chere", "objet"
}

try:
    from nltk.corpus import stopwords
    try:
        FRENCH_STOPWORDS = set(stopwords.words("french"))
    except LookupError:
        import nltk
        nltk.download("stopwords", quiet=True)
        FRENCH_STOPWORDS = set(stopwords.words("french"))
except ImportError:
    FRENCH_STOPWORDS = {
        "le", "la", "les", "un", "une", "des", "de", "du", "et", "ou", "a",
        "au", "aux", "je", "tu", "il", "elle", "nous", "vous", "ils", "elles",
        "ce", "cette", "ces", "mon", "ma", "mes", "que", "qui", "pour", "avec",
        "dans", "sur", "par", "est", "sont", "suis", "ai", "avez", "être", "avoir",
    }

ALL_STOPWORDS = FRENCH_STOPWORDS | FRENCH_STOPWORDS_EXTRA

# Libellés métier lisibles pour chaque code de catégorie (affichage utilisateur)
LIBELLES_CATEGORIES = {
    "sinistre_delai": "Sinistre — délai de traitement",
    "sinistre_refus": "Sinistre — refus de prise en charge",
    "sinistre_reglement": "Sinistre — montant de règlement contesté",
    "prime_facturation": "Prime / facturation",
    "souscription": "Souscription / modification de contrat",
    "service_assure": "Service à l'assuré / relation client",
    "resiliation": "Résiliation / non-renouvellement",
}


def nettoyer_texte_fr(texte: str) -> str:
    """Reproduit exactement le nettoyage appliqué à l'entraînement (notebook, section 2)."""
    texte = texte.lower()
    texte = re.sub(r"[^a-zàâçéèêëîïôûùüÿñæœ\s]", " ", texte)
    mots = texte.split()
    mots = [m for m in mots if m not in ALL_STOPWORDS and len(m) >= 3]
    return " ".join(mots)


class ModeleIndisponible(Exception):
    """Levée lorsque les artefacts du modèle sont introuvables ou corrompus."""


class ModelePrediction:
    """Encapsule le vectoriseur TF-IDF, l'encodeur de catégories et le modèle entraîné."""

    def __init__(self):
        try:
            with open(MODELS_DIR / "tfidf_vectorizer.pkl", "rb") as f:
                self.vectorizer = pickle.load(f)
            with open(MODELS_DIR / "label_encoder.pkl", "rb") as f:
                self.label_encoder = pickle.load(f)
            with open(MODELS_DIR / "logistic_model.pkl", "rb") as f:
                self.model = pickle.load(f)
        except FileNotFoundError as exc:
            raise ModeleIndisponible(
                "Artefacts du modèle introuvables dans models/. "
                "Exécutez d'abord le notebook d'entraînement (section 10 : sauvegarde des artefacts)."
            ) from exc
        except Exception as exc:
            raise ModeleIndisponible(f"Erreur lors du chargement du modèle : {exc}") from exc

        self.noms_termes = np.array(self.vectorizer.get_feature_names_out())

    def predire(self, texte_brut: str, top_n_mots: int = 5):
        """
        Prédit la catégorie d'un e-mail et retourne un dictionnaire complet :
        catégorie prédite, score de confiance, top 3 des catégories probables,
        et les mots ayant le plus contribué à la décision.
        """
        texte_nettoye = nettoyer_texte_fr(texte_brut)

        if not texte_nettoye.strip():
            raise ValueError(
                "Le texte, une fois nettoyé, ne contient plus aucun mot exploitable "
                "(uniquement des formules de politesse ou des mots trop courts)."
            )

        try:
            X = self.vectorizer.transform([texte_nettoye])
            probabilites = self.model.predict_proba(X)[0]
        except Exception as exc:
            raise ModeleIndisponible(f"Erreur lors de la prédiction : {exc}") from exc

        indices_tries = np.argsort(probabilites)[::-1]
        classes = self.label_encoder.classes_

        top3 = [
            {
                "code": classes[i],
                "libelle": LIBELLES_CATEGORIES.get(classes[i], classes[i]),
                "probabilite": round(float(probabilites[i]) * 100, 1),
            }
            for i in indices_tries[:3]
        ]

        categorie_predite = top3[0]["code"]
        indice_predit = list(classes).index(categorie_predite)

        # Explicabilité : contribution de chaque terme présent dans le texte à la classe prédite
        # (produit du poids TF-IDF du terme par le coefficient du modèle pour cette classe)
        vecteur_dense = X.toarray()[0]
        indices_presents = np.nonzero(vecteur_dense)[0]
        coefs_classe = self.model.coef_[indice_predit]
        contributions = vecteur_dense[indices_presents] * coefs_classe[indices_presents]

        ordre = np.argsort(contributions)[::-1][:top_n_mots]
        mots_cles = [
            {"mot": self.noms_termes[indices_presents[i]], "contribution": round(float(contributions[i]), 3)}
            for i in ordre
            if contributions[i] > 0
        ]

        return {
            "categorie": categorie_predite,
            "categorie_libelle": LIBELLES_CATEGORIES.get(categorie_predite, categorie_predite),
            "confiance": top3[0]["probabilite"],
            "top3": top3,
            "mots_cles": mots_cles,
            "texte_nettoye": texte_nettoye,
        }


_instance = None


def get_modele():
    """Singleton — le modèle n'est chargé qu'une seule fois au démarrage du serveur."""
    global _instance
    if _instance is None:
        _instance = ModelePrediction()
    return _instance
