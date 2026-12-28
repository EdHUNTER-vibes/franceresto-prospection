"""Vérification des adresses e-mail par Reoon (vérification groupée, mode « power ») avant leur envoi.

Le résultat de chaque adresse est enregistré dans la table D1 `verifications` ; le moteur d'envoi
(envoyer.py) ne retient que les adresses « safe » ou « role_account » (adresse générique existante).
Les autres résultats (invalid, disabled, catch_all, inbox_full, disposable, spamtrap, unknown) ne
reçoivent rien. Aucun e-mail n'est envoyé par ce script.

Adresses vérifiées : statut « valide », établissement actif, jamais contactées, pas exclues (empreinte),
jamais vérifiées (ou « unknown » / « inbox_full » de plus de 14 jours, revérifiables), dans l'ordre
d'ORDRE (par défaut : établissements nominatives, pros génériques, pros nominatives, établissements
génériques), limitées par les crédits restants (MAX en plus si donné).

Reprise : l'identifiant de la tâche Reoon est inscrit au journal de D1 dès sa création. Un lancement
suivant reprend la tâche non enregistrée au lieu d'en payer une nouvelle (workflow coupé, quota D1…).

Variables : REOON_API_KEY (VERIFICATION_API_KEY dans GitHub), celles de D1 (D1_TEST pour les essais),
ORDRE (cible:type, …), MAX, APERCU=oui (compte seulement, aucun crédit),
DUREE_MAX (minutes d'attente des résultats, 330), REOON_URL (essais), RESUME.
"""

import hashlib
import json
import os
import sys
import time

import requests

sys.path.insert(0, os.path.dirname(__file__))
from commun import D1, Fichier, maintenant  # noqa: E402

REOON = os.environ.get("REOON_URL", "https://emailverifier.reoon.com/api/v1")
ACCEPTES = ("safe", "role_account")
A_REVOIR = ("unknown", "inbox_full")  # revérifiables après 14 jours
MAX_TACHE = 50_000


def reoon(methode: str, chemin: str, **kw) -> dict:
    for essai in range(5):
        try:
            r = requests.request(methode, f"{REOON}/{chemin}", timeout=120, **kw)
            if r.status_code in (429, 500, 502, 503, 504) and essai < 4:
                time.sleep(10 * (essai + 1))
                continue
            corps = r.json()
        except (requests.RequestException, ValueError):
            if essai < 4:
                time.sleep(10 * (essai + 1))
                continue
            raise
        if corps.get("status") == "error":
            raise RuntimeError(f"Reoon : {corps.get('reason')}")
        return corps
    raise RuntimeError("Reoon injoignable")


def credits(cle: str) -> int:
    c = reoon("GET", "check-account-balance/", params={"key": cle})
    return int(c.get("remaining_instant_credits") or 0) + int(c.get("remaining_daily_credits") or 0)


def tache_en_cours(d1: D1) -> str | None:
    """Dernière tâche créée dont les résultats n'ont pas encore été enregistrés."""
    lignes = d1.requete("SELECT tache, detail FROM journal WHERE tache IN ('verification_tache', 'verification_resultats') "
                        "ORDER BY date DESC, rowid DESC LIMIT 20")
    fini = set()
    for l in lignes:
        detail = json.loads(l["detail"] or "{}")
        if l["tache"] == "verification_resultats":
            fini.add(str(detail.get("task_id")))
        elif str(detail.get("task_id")) not in fini:
            return str(detail["task_id"])
    return None


ORDRE = "chr:nominatif,annuaire:generique,annuaire:nominatif,chr:generique"


def ordre(texte: str) -> list[tuple[str, str]]:
    paires = []
    for p in texte.split(","):
        cible, _, type_ = p.strip().partition(":")
        if cible in ("chr", "annuaire", "agence") and type_ in ("generique", "nominatif") and (cible, type_) not in paires:
            paires.append((cible, type_))
    return paires


def candidats(d1: D1, paires: list[tuple[str, str]]) -> list[str]:
    exclues = {l["email_hash"] for l in d1.requete("SELECT DISTINCT email_hash FROM exclusions")}
    limite = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 14 * 86400))
    resultat, vus = [], set()
    for cible, type_ in paires:
        lignes = d1.requete(
            f"""SELECT DISTINCT m.email FROM emails m
                JOIN email_sources s ON s.email = m.email JOIN etablissements e ON e.siret = s.siret
                WHERE m.statut = 'valide' AND e.actif = 1 AND e.cible = ? AND m.type = ?
                  AND NOT EXISTS (SELECT 1 FROM envois v WHERE v.email = m.email)
                  AND NOT EXISTS (SELECT 1 FROM verifications w WHERE w.email = m.email
                                  AND NOT (w.resultat IN {A_REVOIR} AND w.verifie_le < ?))
                ORDER BY m.email""", [cible, type_, limite])
        for l in lignes:
            e = l["email"]
            if e not in vus and hashlib.sha256(e.encode()).hexdigest() not in exclues:
                vus.add(e)
                resultat.append(e)
    return resultat


def attendre(cle: str, task_id: str, duree_max: float) -> dict | None:
    fin = time.time() + duree_max
    while True:
        r = reoon("GET", "get-result-bulk-verification-task/", params={"key": cle, "task_id": task_id})
        statut = r.get("status")
        print(f"Tâche {task_id} : {statut}, {r.get('count_checked')}/{r.get('count_total')} "
              f"({r.get('progress_percentage')} %)", flush=True)
        if statut == "completed" and r.get("results"):
            return r
        if statut not in ("waiting", "running", "completed"):
            raise RuntimeError(f"Reoon : tâche {task_id} en état « {statut} »")
        if time.time() > fin:
            return None
        time.sleep(60)


def resultats(r: dict) -> dict[str, str]:
    brut = r["results"]
    entrees = brut.values() if isinstance(brut, dict) else brut
    return {str(x["email"]).strip().lower(): str(x.get("status") or "unknown") for x in entrees if x.get("email")}


def principal():
    debut = time.time()
    d1 = Fichier(os.environ["D1_TEST"]) if os.environ.get("D1_TEST") else D1()
    cle = os.environ.get("REOON_API_KEY", "")
    apercu = os.environ.get("APERCU", "non") == "oui"
    paires = ordre(os.environ.get("ORDRE") or ORDRE)
    resume = {"ordre": [f"{c}:{t}" for c, t in paires]}

    task_id = tache_en_cours(d1)
    if task_id:
        resume["reprise"] = task_id
        print(f"Reprise de la tâche {task_id} (résultats pas encore enregistrés)")
    else:
        liste = candidats(d1, paires)
        resume["a_verifier"] = len(liste)
        if not cle:
            raise SystemExit("REOON_API_KEY manquant")
        dispo = credits(cle)
        resume["credits"] = dispo
        n = min(len(liste), dispo, MAX_TACHE, int(os.environ.get("MAX") or MAX_TACHE))
        liste = liste[:n]
        resume["soumises"] = n
        print(f"{resume['a_verifier']} adresses à vérifier, {dispo} crédits : {n} soumises")
        if apercu or n < 10:
            if 0 < n < 10:  # Reoon : vérification groupée à partir de 10 adresses
                print("Moins de 10 adresses : rien envoyé à Reoon")
            resume["apercu"] = apercu
            fin(resume, debut)
            return
        r = reoon("POST", "create-bulk-verification-task/",
                  json={"name": f"franceresto {time.strftime('%Y-%m-%d')}", "emails": liste, "key": cle})
        task_id = str(r["task_id"])
        resume.update(task_id=task_id, doublons=r.get("count_duplicates_removed"),
                      rejetees=r.get("count_rejected_emails"))
        d1.journal("verification_tache", {"task_id": task_id, "soumises": n, "date": maintenant()})
        print(f"Tâche Reoon {task_id} créée")

    r = attendre(cle, task_id, float(os.environ.get("DUREE_MAX", "330")) * 60)
    if r is None:
        resume["en_attente"] = True
        print("Résultats pas encore prêts : relancer le workflow plus tard (la tâche sera reprise)")
        fin(resume, debut)
        return
    res = resultats(r)
    date = maintenant()
    lignes = [(e, s, "reoon", task_id, date) for e, s in res.items()]
    d1.inserer("verifications", ["email", "resultat", "fournisseur", "tache", "verifie_le"], lignes,
               "ON CONFLICT (email) DO UPDATE SET resultat = excluded.resultat, fournisseur = excluded.fournisseur, "
               "tache = excluded.tache, verifie_le = excluded.verifie_le")
    par_resultat: dict[str, int] = {}
    for s in res.values():
        par_resultat[s] = par_resultat.get(s, 0) + 1
    resume.update(task_id=task_id, enregistrees=len(lignes), resultats=dict(sorted(par_resultat.items())),
                  envoyables=sum(par_resultat.get(s, 0) for s in ACCEPTES))
    d1.journal("verification_resultats", {"task_id": task_id, "enregistrees": len(lignes),
                                          "resultats": resume["resultats"]})
    fin(resume, debut)


def fin(resume: dict, debut: float):
    resume["duree_s"] = round(time.time() - debut)
    print(json.dumps(resume, ensure_ascii=False, indent=1))
    if os.environ.get("RESUME"):
        with open(os.environ["RESUME"], "w") as f:
            json.dump(resume, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    principal()
