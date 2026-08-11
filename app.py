"""
app.py — Application Flask de classification automatique des e-mails de réclamation.

Mémoire de thèse professionnelle — chapitre 6.
Front : Jinja2/HTML/CSS. Back : Flask. Modèle : régression logistique + TF-IDF (scikit-learn).

Fonctionnalités : authentification par session, saisie libre ou import de fichier (TXT/PDF),
prédiction avec score de confiance et top 3, explicabilité (mots-clés contributifs),
historique filtrable et paginé, tableau de bord agrégé, API JSON pour intégration tierce.
"""
import os
import time
import uuid
import functools
from math import ceil

from flask import (
    Flask, render_template, request, redirect, url_for,
    session, flash, jsonify, abort, g
)
from werkzeug.security import check_password_hash

import database
from ml_utils import get_modele, ModeleIndisponible
from file_utils import extraire_texte, FichierInvalide
from logging_config import configurer_logging

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "cle-de-developpement-a-changer-en-production")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # 5 Mo, cohérent avec file_utils

logger_app, logger_access = configurer_logging(mode_debug=app.debug)

database.initialiser_bdd()


# ---------------------------------------------------------------------------
# Journalisation transverse — un identifiant et une durée par requête
# ---------------------------------------------------------------------------

@app.before_request
def _debut_journalisation():
    g.request_id = uuid.uuid4().hex[:8]
    g.debut_requete = time.perf_counter()


@app.after_request
def _fin_journalisation(response):
    duree_ms = (time.perf_counter() - g.get("debut_requete", time.perf_counter())) * 1000
    utilisateur = session.get("utilisateur", "-")
    logger_access.info(
        f"id={g.get('request_id', '--------')} method={request.method} path={request.path} "
        f"status={response.status_code} duree_ms={duree_ms:.1f} utilisateur={utilisateur} "
        f"ip={request.remote_addr}"
    )
    return response


@app.teardown_request
def _erreur_non_geree(exception=None):
    if exception is not None:
        logger_app.error(
            f"id={g.get('request_id', '--------')} exception non gérée sur {request.path} : {exception}",
            exc_info=exception,
        )


# ---------------------------------------------------------------------------
# Authentification
# ---------------------------------------------------------------------------

def connexion_requise(vue):
    @functools.wraps(vue)
    def wrapper(*args, **kwargs):
        if "utilisateur" not in session:
            return redirect(url_for("login", suivant=request.path))
        return vue(*args, **kwargs)
    return wrapper


@app.route("/login", methods=["GET", "POST"])
def login():
    if "utilisateur" in session:
        return redirect(url_for("predire"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        utilisateur = database.obtenir_utilisateur(username)

        if utilisateur is None or not check_password_hash(utilisateur["password_hash"], password):
            logger_app.warning(
                f"id={g.request_id} échec de connexion pour l'identifiant '{username}' depuis {request.remote_addr}"
            )
            flash("Identifiant ou mot de passe incorrect.", "erreur")
            return render_template("login.html"), 401

        session["utilisateur"] = username
        logger_app.info(f"id={g.request_id} connexion réussie : utilisateur='{username}'")
        suivant = request.args.get("suivant") or url_for("predire")
        return redirect(suivant)

    return render_template("login.html")


@app.route("/logout")
def logout():
    utilisateur = session.pop("utilisateur", None)
    if utilisateur:
        logger_app.info(f"id={g.request_id} déconnexion : utilisateur='{utilisateur}'")
    flash("Vous avez été déconnecté.", "info")
    return redirect(url_for("login"))


# ---------------------------------------------------------------------------
# Prédiction (page principale)
# ---------------------------------------------------------------------------

@app.route("/", methods=["GET", "POST"])
@connexion_requise
def predire():
    resultat = None
    texte_soumis = ""

    if request.method == "POST":
        fichier = request.files.get("fichier")
        texte_saisi = request.form.get("texte", "").strip()

        try:
            if fichier and fichier.filename:
                texte_soumis = extraire_texte(fichier)
            elif texte_saisi:
                texte_soumis = texte_saisi
            else:
                flash("Veuillez saisir un texte ou importer un fichier (.txt ou .pdf).", "erreur")
                return render_template("predict.html", resultat=None, texte_soumis="")

            debut_prediction = time.perf_counter()
            modele = get_modele()
            resultat = modele.predire(texte_soumis)
            duree_prediction_ms = (time.perf_counter() - debut_prediction) * 1000

            database.enregistrer_prediction(texte_soumis, resultat, session["utilisateur"])

            logger_app.info(
                f"id={g.request_id} prédiction OK : utilisateur='{session['utilisateur']}' "
                f"longueur_texte={len(texte_soumis)} categorie={resultat['categorie']} "
                f"confiance={resultat['confiance']} duree_ms={duree_prediction_ms:.1f}"
            )

        except FichierInvalide as exc:
            logger_app.warning(f"id={g.request_id} fichier invalide : {exc}")
            flash(str(exc), "erreur")
        except ValueError as exc:
            logger_app.warning(f"id={g.request_id} texte non exploitable : {exc}")
            flash(str(exc), "erreur")
        except ModeleIndisponible as exc:
            logger_app.error(f"id={g.request_id} modèle indisponible : {exc}")
            flash(f"Erreur du modèle : {exc}", "erreur")
        except Exception as exc:  # filet de sécurité générique, jamais de trace brute à l'utilisateur
            flash("Une erreur inattendue est survenue lors du traitement. Réessayez.", "erreur")
            logger_app.exception(f"id={g.request_id} erreur inattendue lors de la prédiction")

    return render_template("predict.html", resultat=resultat, texte_soumis=texte_soumis)


# ---------------------------------------------------------------------------
# API JSON (intégration tierce — section 6.3 du mémoire)
# ---------------------------------------------------------------------------

@app.route("/api/predict", methods=["POST"])
@connexion_requise
def api_predict():
    donnees = request.get_json(silent=True) or {}
    texte = donnees.get("texte", "").strip()

    if not texte:
        logger_app.warning(f"id={g.request_id} appel API avec champ 'texte' vide")
        return jsonify({"erreur": "Le champ 'texte' est requis et ne peut pas être vide."}), 400

    try:
        debut_prediction = time.perf_counter()
        modele = get_modele()
        resultat = modele.predire(texte)
        duree_prediction_ms = (time.perf_counter() - debut_prediction) * 1000

        database.enregistrer_prediction(texte, resultat, session["utilisateur"])

        logger_app.info(
            f"id={g.request_id} prédiction API OK : utilisateur='{session['utilisateur']}' "
            f"longueur_texte={len(texte)} categorie={resultat['categorie']} "
            f"confiance={resultat['confiance']} duree_ms={duree_prediction_ms:.1f}"
        )
        return jsonify(resultat), 200

    except ValueError as exc:
        logger_app.warning(f"id={g.request_id} API — texte non exploitable : {exc}")
        return jsonify({"erreur": str(exc)}), 422
    except ModeleIndisponible as exc:
        logger_app.error(f"id={g.request_id} API — modèle indisponible : {exc}")
        return jsonify({"erreur": f"Modèle indisponible : {exc}"}), 503
    except Exception as exc:
        logger_app.exception(f"id={g.request_id} API — erreur interne")
        return jsonify({"erreur": "Erreur interne du serveur."}), 500


# ---------------------------------------------------------------------------
# Historique — recherche, filtre, pagination, suppression
# ---------------------------------------------------------------------------

@app.route("/historique")
@connexion_requise
def historique():
    recherche = request.args.get("q", "").strip()
    categorie = request.args.get("categorie", "").strip()
    page = max(1, request.args.get("page", 1, type=int))

    resultats = database.rechercher_historique(recherche=recherche, categorie=categorie, page=page)

    return render_template(
        "historique.html",
        resultats=resultats,
        recherche=recherche,
        categorie_filtre=categorie,
        categories=list(get_modele().label_encoder.classes_) if _modele_pret() else [],
    )


@app.route("/historique/<int:id_prediction>/supprimer", methods=["POST"])
@connexion_requise
def supprimer_historique(id_prediction):
    supprime = database.supprimer_prediction(id_prediction, session["utilisateur"])
    if supprime:
        logger_app.info(
            f"id={g.request_id} suppression historique : id={id_prediction} "
            f"par utilisateur='{session['utilisateur']}'"
        )
        flash("Prédiction supprimée de l'historique.", "info")
    else:
        logger_app.warning(
            f"id={g.request_id} tentative de suppression d'un id inexistant : {id_prediction}"
        )
        flash("Cette prédiction n'existe plus.", "erreur")
    return redirect(url_for("historique", **request.args))


# ---------------------------------------------------------------------------
# Dashboard
# ---------------------------------------------------------------------------

@app.route("/dashboard")
@connexion_requise
def dashboard():
    stats = database.statistiques_dashboard()
    return render_template("dashboard.html", stats=stats)


# ---------------------------------------------------------------------------
# Utilitaires internes et gestion d'erreurs globales
# ---------------------------------------------------------------------------

def _modele_pret():
    try:
        get_modele()
        return True
    except ModeleIndisponible:
        return False


@app.errorhandler(404)
def page_introuvable(e):
    logger_app.warning(f"id={g.get('request_id', '--------')} 404 sur {request.path}")
    return render_template("erreur.html", code=404, message="Page introuvable."), 404


@app.errorhandler(413)
def fichier_trop_volumineux(e):
    logger_app.warning(f"id={g.get('request_id', '--------')} fichier trop volumineux (>5 Mo) refusé")
    flash("Le fichier envoyé dépasse la taille maximale autorisée (5 Mo).", "erreur")
    return redirect(url_for("predire"))


@app.errorhandler(500)
def erreur_serveur(e):
    logger_app.error(f"id={g.get('request_id', '--------')} erreur 500 sur {request.path} : {e}")
    return render_template("erreur.html", code=500, message="Erreur interne du serveur."), 500


if __name__ == "__main__":
    logger_app.info("Démarrage du serveur Flask (mode développement).")
    app.run(debug=True, host="0.0.0.0", port=5000)
