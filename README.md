# Application de classification des e-mails de réclamation

Application Flask professionnelle pour la classification automatique des e-mails de
réclamation clients — Société Générale Assurances, Datalab / IA Factory.
Mémoire de thèse professionnelle, chapitre 6.

## Prérequis

- Python 3.10+
- Les artefacts du modèle entraîné (`models/tfidf_vectorizer.pkl`, `models/label_encoder.pkl`,
  `models/logistic_model.pkl`) — déjà inclus dans ce dépôt, générés par le notebook
  `classification_reclamations_complet.ipynb`.

## Installation

```bash
python -m venv venv
source venv/bin/activate        # Windows : venv\Scripts\activate
pip install -r requirements.txt
python -c "import nltk; nltk.download('stopwords')"
```

## Lancement en local

```bash
python app.py
```

L'application est accessible sur **http://127.0.0.1:5000**.

## Identifiants de test

Un utilisateur de démonstration est créé automatiquement au premier lancement
(dans `data/historique.db`) :

- **Identifiant :** `demo`
- **Mot de passe :** `Demo2026!`

Pour changer ces identifiants par défaut, modifiez les paramètres de
`database.initialiser_bdd()` dans `app.py` avant le premier lancement, ou supprimez
`data/historique.db` pour forcer une réinitialisation avec de nouveaux identifiants.

## Fonctionnalités

| Fonctionnalité | Route | Détail |
|---|---|---|
| Connexion | `/login` | Authentification par session, mot de passe haché (Werkzeug) |
| Prédiction | `/` | Saisie libre ou import de fichier (.txt, .pdf), résultat + top 3 + mots-clés explicatifs |
| API JSON | `/api/predict` (POST) | Intégration programmatique, réponse JSON |
| Historique | `/historique` | Recherche plein texte, filtre par catégorie, pagination, suppression |
| Dashboard | `/dashboard` | Indicateurs agrégés, graphiques (Chart.js), dernières prédictions |

## Appel à l'API

```bash
curl -X POST http://127.0.0.1:5000/api/predict \
  -H "Content-Type: application/json" \
  --cookie "session=<cookie_de_session_apres_login>" \
  -d '{"texte": "Bonjour, je conteste le refus de prise en charge de mon sinistre."}'
```

> L'API nécessite une session authentifiée (comme le reste de l'application). Pour une
> intégration système tierce en production, remplacer l'authentification par session par
> une authentification par jeton (API key ou OAuth2), non implémentée dans cette version
> de démonstration.

## Journalisation (logs)

L'application tient deux journaux distincts dans `logs/`, avec rotation automatique
(5 Mo par fichier, 5 fichiers d'historique conservés) :

- **`logs/app.log`** — journal applicatif : connexions réussies/échouées, prédictions
  (métadonnées uniquement), erreurs et exceptions.
- **`logs/access.log`** — journal d'accès structuré : une ligne par requête HTTP
  (identifiant de requête, méthode, route, code retour, durée, utilisateur, IP).

Chaque requête a un identifiant unique (`id=xxxxxxxx`) présent dans les deux journaux,
ce qui permet de retracer le traitement complet d'une requête donnée.

**Confidentialité (cohérent avec la section 6.5 du mémoire) :** le texte des e-mails de
réclamation n'est **jamais** écrit dans les journaux — seules des métadonnées non
sensibles y figurent (longueur du texte, catégorie prédite, score de confiance, durée).

## Déploiement

Trois options prêtes à l'emploi (voir section 6.4 du mémoire) :

- **Render / Heroku :** utiliser le `Procfile` fourni (`gunicorn app:app`).
- **Docker :** `docker build -t reclamations-ia . && docker run -p 5000:5000 reclamations-ia`
- **Gunicorn local :** `gunicorn app:app --bind 0.0.0.0:5000`

## Sécurité et conformité (section 6.5 du mémoire)

- Mots de passe hachés (jamais stockés en clair).
- Aucune donnée transmise à un service tiers : tout le traitement (nettoyage, vectorisation,
  prédiction) s'exécute localement.
- Le fichier `data/historique.db` est exclu du contrôle de version (voir `.gitignore`).
- **Avant tout déploiement en production réelle**, ajouter : HTTPS, authentification par
  jeton pour l'API, anonymisation des textes conservés dans l'historique, journalisation
  des accès conforme RGPD, et remplacement de la clé secrète Flask par une valeur générée
  et stockée en variable d'environnement (`SECRET_KEY`).

## Accessibilité (section 6.6 du mémoire)

- Contrastes de couleurs conformes (texte foncé sur fond clair, ratio AA minimum).
- Focus clavier visible sur tous les champs interactifs (`:focus-visible`).
- Structure HTML sémantique (labels associés, hiérarchie de titres, `aria-label` sur la navigation).
- Interface responsive (mobile, tablette, ordinateur) — voir `static/css/style.css`.

## Architecture

Voir `static/img/architecture.svg` :

```
Utilisateur → Interface Flask → Prétraitement → TF-IDF → Régression logistique
   → Résultat (top 3 + explicabilité) → Historique SQLite → Dashboard
```
