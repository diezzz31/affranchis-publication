# Publication automatique @affranchisclub

Ce dépôt publie les carrousels Instagram tout seul, chaque jour à 19h (heure de Paris),
via l'API officielle d'Instagram. Il tourne sur GitHub Actions : il n'a besoin ni de Claude,
ni d'un ordinateur allumé. Coût : 0 €.

Règles intégrées : 2 posts par jour au maximum, aucun like, aucun suivi, aucun message.
Un post ne part que s'il est **validé**.

## Comment ça marche

- Chaque post est un dossier dans `posts/` : les slides `01.jpg`, `02.jpg`… (JPEG, 2 à 10),
  `legende.txt`, et `post.json` (date, heure, validé ou non, statut).
- Trois fois par soir, GitHub lance `publier.py`. Le script attend 19h00 pile, publie les posts
  validés du jour, puis note `"statut": "publie"` et le lien du post dans `post.json`.
- Si une publication échoue, GitHub t'envoie un e-mail.

## Valider un post

Onglet **Actions** → **Valider un post** → **Run workflow** → tape le nom du dossier
(ou `TOUS`) → **Run**. Pour bloquer un post, décoche la case.

## Publier tout de suite ou tester

Onglet **Actions** → **Publication Instagram** → **Run workflow** :
- `verifier` : teste le jeton et les images, ne publie rien ;
- `maintenant` + nom du dossier : publie ce post tout de suite.

## Ajouter des posts

Ajoute un dossier dans `posts/` (bouton **Add file → Upload files** sur GitHub, ou demande à Claude).

## Mise en place (une seule fois)

1. Instagram : compte **professionnel**, relié à une **page Facebook**.
2. Une app Meta (developers.facebook.com) et un **jeton de page sans expiration**.
3. Ce jeton dans **Settings → Secrets and variables → Actions → New repository secret**,
   nom `IG_TOKEN`. Ne le colle nulle part ailleurs.
4. Ce dépôt en **public** (Settings → General → Danger Zone → Change visibility) :
   Instagram doit pouvoir télécharger les images. Le jeton, lui, reste secret.

Si un jour le jeton cesse de marcher (changement de mot de passe Facebook, par exemple),
refais l'étape 2 et remplace le secret `IG_TOKEN`.
