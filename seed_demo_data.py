"""
seed_demo_data.py — Insère un historique de démonstration fictif dans la base
de l'application, en appelant réellement ml_utils.predire() pour chaque texte
(les scores de confiance affichés proviennent donc d'une vraie exécution du
modèle, pas de valeurs inventées).

OPTION A (script autonome) : exécuter manuellement une seule fois, quand
souhaité, avec :
    python seed_demo_data.py

Aucune donnée réelle de Société Générale Assurances n'est utilisée : tous les
textes ci-dessous sont des exemples fictifs génériques.
"""
import sys
sys.path.insert(0, ".")

import database
from ml_utils import get_modele, ModeleIndisponible

# 2 exemples fictifs par catégorie, soit 14 prédictions au total.
EXEMPLES_DEMO = [
    "Bonjour, cela fait plus de 20 jours que j'attends une réponse concernant mon sinistre déclaré le 15/01/2026.",
    "Bonjour, mon dossier de sinistre numéro CTR-291847 n'a toujours pas été traité malgré mes relances.",

    "Bonjour, je conteste le refus de prise en charge de mon sinistre déclaré le 03/02/2026.",
    "Bonjour, vous avez refusé d'indemniser mon sinistre numéro CTR-558102 et je ne comprends pas les motifs invoqués.",

    "Bonjour, le montant du règlement proposé pour mon sinistre du 10/12/2025 est très inférieur à mes attentes.",
    "Bonjour, je conteste le montant de l'indemnisation versée sur mon dossier numéro CTR-673920.",

    "Bonjour, j'ai constaté une erreur de facturation sur ma prime d'assurance d'un montant de 215 euros.",
    "Bonjour, le montant prélevé pour mon contrat numéro CTR-104857 ne correspond pas à ce qui était prévu.",

    "Bonjour, je souhaite modifier les garanties de mon contrat numéro CTR-582910 souscrit le 12/09/2025.",
    "Bonjour, ma demande de souscription du 20/01/2026 n'a toujours pas été validée par vos services.",

    "Bonjour, je suis insatisfait de la qualité du service client lors de mon dernier échange téléphonique.",
    "Bonjour, mon conseiller ne répond pas à mes appels concernant mon contrat numéro CTR-719204.",

    "Bonjour, je souhaite résilier mon contrat numéro CTR-447213 à compter du mois prochain.",
    "Bonjour, je conteste le non-renouvellement automatique de mon contrat intervenu récemment.",
]


def peupler_historique(utilisateur="demo"):
    database.initialiser_bdd()
    modele = get_modele()

    inserees, ignorees = 0, 0
    for texte in EXEMPLES_DEMO:
        try:
            resultat = modele.predire(texte)
            database.enregistrer_prediction(texte, resultat, utilisateur)
            inserees += 1
        except (ValueError, ModeleIndisponible) as exc:
            print(f"[ignoré] {texte[:50]}... -> {exc}")
            ignorees += 1

    print(f"{inserees} prédictions insérées, {ignorees} ignorées.")


if __name__ == "__main__":
    peupler_historique()
