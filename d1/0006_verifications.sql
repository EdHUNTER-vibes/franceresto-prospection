-- Vérification des adresses par un service externe (Reoon, mode « power ») avant tout envoi de prospection.
-- Décembre 2026 : ≈ 9 % de rebonds sur les envois SES (au-delà de ≈ 5 %, SES peut suspendre le compte).
-- Table propre à D1 (absente du fichier de travail) : la synchronisation ne la lit ni ne l'écrit.
-- Le moteur d'envoi ne retient que les adresses dont le résultat est « safe » ou « role_account ».
-- Ajout seul. Rejouable.
CREATE TABLE IF NOT EXISTS verifications (
  email        TEXT PRIMARY KEY,          -- en minuscules, comme emails.email
  resultat     TEXT NOT NULL,             -- statut Reoon : safe, role_account, catch_all, invalid, disabled,
                                          -- disposable, inbox_full, spamtrap, unknown
  fournisseur  TEXT NOT NULL DEFAULT 'reoon',
  tache        TEXT,                      -- identifiant de la vérification groupée chez le fournisseur
  verifie_le   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS verif_resultat ON verifications (resultat);
