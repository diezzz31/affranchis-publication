#!/usr/bin/env python3
"""Publie les carrousels @affranchisclub via l'API officielle Instagram (Graph API).

Chaque post est un dossier dans posts/ :
  01.jpg, 02.jpg...   les slides, dans l'ordre (JPEG, 4:5)
  legende.txt         la légende
  post.json           {"date": "AAAA-MM-JJ", "heure": "19:00", "valide": true, "statut": "a_publier"}

Un post part seulement si "valide" vaut true et "statut" vaut "a_publier",
quand sa date et son heure (heure de Paris) sont arrivées.

Modes :
  python publier.py verifier          teste le jeton et les images, ne publie rien
  python publier.py planifie          publie ce qui est dû (lancé par le planificateur)
  python publier.py maintenant DOSSIER  publie ce dossier tout de suite (s'il est validé)

Secret nécessaire : IG_TOKEN (jeton de page Facebook, sans expiration).
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

GRAPH = "https://graph.facebook.com"
PARIS = ZoneInfo("Europe/Paris")
RACINE = Path(__file__).resolve().parent
POSTS = RACINE / "posts"
MAX_PAR_JOUR = 2            # règle du compte : 2 posts par jour au maximum
ATTENTE_MAX = timedelta(minutes=50)   # le planificateur démarre un peu avant l'heure
RETARD_MAX = timedelta(hours=20)      # au-delà, on ne rattrape pas un post manqué


def appel(methode, chemin, **params):
    params["access_token"] = os.environ["IG_TOKEN"]
    donnees = urllib.parse.urlencode(params).encode()
    url = f"{GRAPH}/{chemin}"
    if methode == "GET":
        req = urllib.request.Request(f"{url}?{donnees.decode()}")
    else:
        req = urllib.request.Request(url, data=donnees, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        corps = e.read().decode(errors="replace")
        raise SystemExit(f"Erreur API Instagram ({e.code}) sur {chemin} : {corps}")


def compte_instagram():
    """Retrouve l'ID du compte Instagram relié à la page du jeton."""
    if os.environ.get("IG_USER_ID"):
        return os.environ["IG_USER_ID"]
    page = appel("GET", "me", fields="name,instagram_business_account{id,username}")
    ig = page.get("instagram_business_account")
    if not ig:
        raise SystemExit(
            "Le jeton ne donne accès à aucun compte Instagram pro. "
            "Vérifie que @affranchisclub est bien relié à la page Facebook "
            "et que le jeton est un jeton de PAGE (pas un jeton utilisateur)."
        )
    print(f"Page Facebook : {page.get('name')} -> Instagram @{ig.get('username')}")
    return ig["id"]


def url_publique(chemin_fichier):
    rel = chemin_fichier.relative_to(RACINE).as_posix()
    depot = os.environ["GITHUB_REPOSITORY"]
    commit = os.environ.get("GITHUB_SHA", "main")
    return f"https://raw.githubusercontent.com/{depot}/{commit}/{urllib.parse.quote(rel)}"


def lire_post(dossier):
    meta = json.loads((dossier / "post.json").read_text(encoding="utf-8"))
    slides = sorted(p for p in dossier.iterdir() if p.suffix.lower() in (".jpg", ".jpeg"))
    legende = (dossier / "legende.txt").read_text(encoding="utf-8").strip()
    quand = datetime.fromisoformat(f"{meta['date']}T{meta.get('heure', '19:00')}").replace(tzinfo=PARIS)
    return meta, slides, legende, quand


def verifier_post(dossier, slides, legende):
    erreurs = []
    if not 2 <= len(slides) <= 10:
        erreurs.append(f"{len(slides)} slides (un carrousel en accepte 2 à 10)")
    if len(legende) > 2200:
        erreurs.append(f"légende trop longue ({len(legende)} caractères, max 2200)")
    if legende.count("#") > 30:
        erreurs.append("plus de 30 hashtags")
    for s in slides:
        if s.stat().st_size > 8 * 1024 * 1024:
            erreurs.append(f"{s.name} dépasse 8 Mo")
    return erreurs


def attendre_conteneur(cid):
    for _ in range(60):
        etat = appel("GET", cid, fields="status_code,status")
        code = etat.get("status_code")
        if code == "FINISHED":
            return
        if code in ("ERROR", "EXPIRED"):
            raise SystemExit(f"Instagram a refusé le média {cid} : {etat}")
        time.sleep(5)
    raise SystemExit(f"Le média {cid} n'est toujours pas prêt après 5 minutes")


def publier(ig_id, dossier):
    meta, slides, legende, _ = lire_post(dossier)
    erreurs = verifier_post(dossier, slides, legende)
    if erreurs:
        raise SystemExit(f"{dossier.name} : " + " ; ".join(erreurs))

    print(f"Publication de {dossier.name} ({len(slides)} slides)")
    enfants = []
    for s in slides:
        r = appel("POST", f"{ig_id}/media", image_url=url_publique(s), is_carousel_item="true")
        enfants.append(r["id"])
    for cid in enfants:
        attendre_conteneur(cid)

    carrousel = appel("POST", f"{ig_id}/media", media_type="CAROUSEL",
                      children=",".join(enfants), caption=legende)["id"]
    attendre_conteneur(carrousel)
    media_id = appel("POST", f"{ig_id}/media_publish", creation_id=carrousel)["id"]
    lien = appel("GET", media_id, fields="permalink").get("permalink", "")
    print(f"Publié : {lien}")

    meta["statut"] = "publie"
    meta["publie_le"] = datetime.now(PARIS).isoformat(timespec="minutes")
    meta["lien"] = lien
    (dossier / "post.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def publies_aujourdhui():
    jour = datetime.now(PARIS).date().isoformat()
    n = 0
    for d in POSTS.iterdir():
        if (d / "post.json").exists():
            m = json.loads((d / "post.json").read_text(encoding="utf-8"))
            if m.get("statut") == "publie" and m.get("publie_le", "").startswith(jour):
                n += 1
    return n


def mode_verifier():
    ig_id = compte_instagram()
    quota = appel("GET", f"{ig_id}/content_publishing_limit", fields="quota_usage,config")
    print(f"Quota API utilisé sur 24 h : {quota}")
    for d in sorted(POSTS.iterdir()):
        if not (d / "post.json").exists():
            continue
        meta, slides, legende, quand = lire_post(d)
        erreurs = verifier_post(d, slides, legende)
        for s in slides:  # chaque image doit être lisible publiquement par Instagram
            try:
                urllib.request.urlopen(urllib.request.Request(url_publique(s), method="HEAD"), timeout=30)
            except Exception as e:
                erreurs.append(f"{s.name} inaccessible en ligne ({e})")
        etat = "OK" if not erreurs else "PROBLÈME : " + " ; ".join(erreurs)
        print(f"- {d.name} | {quand:%d/%m %H:%M} | valide={meta.get('valide')} | {meta.get('statut')} | {etat}")
    print("Vérification terminée, rien n'a été publié.")


def mode_planifie():
    maintenant = datetime.now(PARIS)
    candidats = []
    for d in sorted(POSTS.iterdir()):
        if not (d / "post.json").exists():
            continue
        meta, _, _, quand = lire_post(d)
        if meta.get("statut") != "a_publier":
            continue
        if not meta.get("valide"):
            if quand <= maintenant + ATTENTE_MAX:
                print(f"{d.name} n'est pas validé : il ne partira pas.")
            continue
        if maintenant - RETARD_MAX <= quand <= maintenant + ATTENTE_MAX:
            candidats.append((quand, d))
    if not candidats:
        print("Rien à publier maintenant.")
        return
    ig_id = compte_instagram()
    for quand, d in sorted(candidats):
        if publies_aujourdhui() >= MAX_PAR_JOUR:
            print(f"Limite de {MAX_PAR_JOUR} posts par jour atteinte, {d.name} attendra.")
            break
        attente = (quand - datetime.now(PARIS)).total_seconds()
        if attente > 0:
            print(f"Attente de {int(attente // 60)} min jusqu'à {quand:%H:%M} (Paris)")
            time.sleep(attente)
        publier(ig_id, d)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "verifier"
    if mode == "verifier":
        mode_verifier()
    elif mode == "planifie":
        mode_planifie()
    elif mode == "maintenant":
        d = POSTS / sys.argv[2]
        meta, *_ = lire_post(d)
        if not meta.get("valide"):
            raise SystemExit(f"{d.name} n'est pas validé (\"valide\": false dans post.json)")
        if meta.get("statut") == "publie":
            raise SystemExit(f"{d.name} est déjà publié : {meta.get('lien')}")
        if publies_aujourdhui() >= MAX_PAR_JOUR:
            raise SystemExit(f"Limite de {MAX_PAR_JOUR} posts par jour déjà atteinte")
        publier(compte_instagram(), d)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
