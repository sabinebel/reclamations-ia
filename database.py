"""
database.py — Couche d'accès à la base SQLite (utilisateurs + historique des prédictions).

Conforme à la section 5.2.1 du mémoire (base de données locale) et section 6.5
(conformité réglementaire : le texte des e-mails n'est jamais transmis à un service tiers,
tout le traitement reste local).
"""
import sqlite3
import json
from pathlib import Path
from datetime import datetime, timedelta

from werkzeug.security import generate_password_hash

DB_PATH = Path(__file__).parent / "data" / "historique.db"
DB_PATH.parent.mkdir(exist_ok=True)


def get_connexion():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def initialiser_bdd(utilisateur_demo="demo", mot_de_passe_demo="Demo2026!"):
    """Crée les tables si nécessaire et insère un utilisateur de démonstration."""
    conn = get_connexion()
    cur = conn.cursor()

    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            date_creation TEXT NOT NULL
        )
    """)

    cur.execute("""
        CREATE TABLE IF NOT EXISTS historique (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            texte TEXT NOT NULL,
            categorie TEXT NOT NULL,
            categorie_libelle TEXT NOT NULL,
            confiance REAL NOT NULL,
            top3_json TEXT NOT NULL,
            mots_cles_json TEXT NOT NULL,
            utilisateur TEXT NOT NULL,
            horodatage TEXT NOT NULL
        )
    """)
    cur.execute("CREATE INDEX IF NOT EXISTS idx_historique_categorie ON historique(categorie)")
    cur.execute("CREATE INDEX IF NOT EXISTS idx_historique_horodatage ON historique(horodatage)")

    cur.execute("SELECT COUNT(*) FROM users WHERE username = ?", (utilisateur_demo,))
    if cur.fetchone()[0] == 0:
        cur.execute(
            "INSERT INTO users (username, password_hash, date_creation) VALUES (?, ?, ?)",
            (utilisateur_demo, generate_password_hash(mot_de_passe_demo), datetime.utcnow().isoformat()),
        )

    conn.commit()
    conn.close()


def obtenir_utilisateur(username: str):
    conn = get_connexion()
    row = conn.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    conn.close()
    return row


def enregistrer_prediction(texte, resultat, utilisateur):
    conn = get_connexion()
    conn.execute(
        """INSERT INTO historique
           (texte, categorie, categorie_libelle, confiance, top3_json, mots_cles_json, utilisateur, horodatage)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            texte,
            resultat["categorie"],
            resultat["categorie_libelle"],
            resultat["confiance"],
            json.dumps(resultat["top3"], ensure_ascii=False),
            json.dumps(resultat["mots_cles"], ensure_ascii=False),
            utilisateur,
            datetime.utcnow().isoformat(),
        ),
    )
    conn.commit()
    conn.close()


def rechercher_historique(recherche="", categorie="", page=1, par_page=15):
    """Recherche + filtre + pagination sur l'historique des prédictions."""
    conn = get_connexion()
    conditions = []
    params = []

    if recherche:
        conditions.append("texte LIKE ?")
        params.append(f"%{recherche}%")
    if categorie:
        conditions.append("categorie = ?")
        params.append(categorie)

    where_clause = f"WHERE {' AND '.join(conditions)}" if conditions else ""

    total = conn.execute(f"SELECT COUNT(*) FROM historique {where_clause}", params).fetchone()[0]

    offset = (page - 1) * par_page
    lignes = conn.execute(
        f"""SELECT * FROM historique {where_clause}
            ORDER BY horodatage DESC LIMIT ? OFFSET ?""",
        params + [par_page, offset],
    ).fetchall()
    conn.close()

    return {
        "lignes": lignes,
        "total": total,
        "page": page,
        "par_page": par_page,
        "nb_pages": max(1, (total + par_page - 1) // par_page),
    }


def supprimer_prediction(id_prediction: int, utilisateur: str) -> bool:
    """Supprime une entrée de l'historique. Retourne False si l'entrée n'existe pas."""
    conn = get_connexion()
    cur = conn.execute("DELETE FROM historique WHERE id = ?", (id_prediction,))
    conn.commit()
    supprime = cur.rowcount > 0
    conn.close()
    return supprime


def statistiques_dashboard():
    """Agrège les indicateurs affichés sur le tableau de bord (section 5.4.1 de la mission)."""
    conn = get_connexion()

    total = conn.execute("SELECT COUNT(*) FROM historique").fetchone()[0]

    confiance_moyenne_row = conn.execute("SELECT AVG(confiance) FROM historique").fetchone()[0]
    confiance_moyenne = round(confiance_moyenne_row, 1) if confiance_moyenne_row else 0.0

    repartition = conn.execute(
        """SELECT categorie, categorie_libelle, COUNT(*) as nombre
           FROM historique GROUP BY categorie ORDER BY nombre DESC"""
    ).fetchall()

    date_limite = (datetime.utcnow() - timedelta(days=13)).date().isoformat()
    historique_journalier = conn.execute(
        """SELECT substr(horodatage, 1, 10) as jour, COUNT(*) as nombre
           FROM historique
           WHERE substr(horodatage, 1, 10) >= ?
           GROUP BY jour ORDER BY jour ASC""",
        (date_limite,),
    ).fetchall()

    dernieres_predictions = conn.execute(
        "SELECT * FROM historique ORDER BY horodatage DESC LIMIT 5"
    ).fetchall()

    conn.close()

    return {
        "total": total,
        "confiance_moyenne": confiance_moyenne,
        "repartition": repartition,
        "historique_journalier": historique_journalier,
        "dernieres_predictions": dernieres_predictions,
    }
