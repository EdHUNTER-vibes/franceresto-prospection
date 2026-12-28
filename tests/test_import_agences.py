# Import des agences (CIBLE=agence) : python3 -I tests/test_import_agences.py (duckdb, osmium, pyproj installés)
import glob, os, sqlite3, sys, tempfile
import duckdb
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
d = tempfile.mkdtemp()
con=duckdb.connect()
con.execute("""create table e as select * from (values
 ('11111111100011','111111111','68.31Z','Immo Un','A','O','1 rue A','35000','RENNES','35238',1.0,1.0),
 ('22222222200022','222222222','68.31Z','Immo Deux','A','O','2 rue B','35400','SAINT-MALO','35288',1.0,1.0),
 ('33333333300033','333333333','68.31Z',NULL,'A','O','3 rue C','35000','RENNES','35238',1.0,1.0),
 ('44444444400044','444444444','68.31Z','Ferme','F','O','4 rue D','35000','RENNES','35238',1.0,1.0),
 ('55555555500055','555555555','56.10A','Resto','A','O','5 rue E','35000','RENNES','35238',1.0,1.0),
 ('66666666600066','666666666','68.31Z','Cachee','A','P','6 rue F','35000','RENNES','35238',1.0,1.0),
 ('77777777700077','777777777','68.31Z','Hors zone','A','O','7 rue G','75001','PARIS','75101',1.0,1.0)
) t(siret,siren,activitePrincipaleEtablissement,enseigne1Etablissement,etatAdministratifEtablissement,statutDiffusionEtablissement,libelleVoieEtablissement,codePostalEtablissement,libelleCommuneEtablissement,codeCommuneEtablissement,x,y)""")
con.execute("alter table e add column denominationUsuelleEtablissement varchar; alter table e add column numeroVoieEtablissement varchar; alter table e add column indiceRepetitionEtablissement varchar; alter table e add column typeVoieEtablissement varchar; alter table e add column trancheEffectifsEtablissement varchar; alter table e add column dateCreationEtablissement varchar; alter table e add column coordonneeLambertAbscisseEtablissement varchar; alter table e add column coordonneeLambertOrdonneeEtablissement varchar")
con.execute("update e set coordonneeLambertAbscisseEtablissement='350000', coordonneeLambertOrdonneeEtablissement='6790000'")
con.execute(f"copy e to '{d}/e.parquet' (format parquet)")
con.execute("""create table u as select * from (values
 ('111111111','Immo Un SAS','5710','O',NULL,NULL),('222222222','Immo Deux SARL','5499','O',NULL,NULL),
 ('333333333',NULL,'1000','O','Jean','Dupont'),('444444444','F','5710','O',NULL,NULL),('555555555','R','5710','O',NULL,NULL),
 ('666666666','C','5710','O',NULL,NULL),('777777777','H','5710','O',NULL,NULL)) t(siren,denominationUniteLegale,categorieJuridiqueUniteLegale,statutDiffusionUniteLegale,prenomUsuelUniteLegale,nomUniteLegale)""")
con.execute(f"copy u to '{d}/u.parquet' (format parquet)")
os.environ.update(SIRENE_ETAB=f'{d}/e.parquet', SIRENE_UL=f'{d}/u.parquet', DEPARTEMENTS='35')
sys.path.insert(0,'scripts')
import import_etablissements as imp
soc=imp.lire_sirene(['35'],'agence',False); ei=imp.lire_sirene(['35'],'agence',True); chr_=imp.lire_sirene(['35'],'chr',False)
print([ (e['siret'],e['categorie']) for e in soc]); print([(e['siret'],e['categorie'],e['nom']) for e in ei]); print([e['categorie'] for e in chr_])
assert [e['siret'] for e in soc]==['11111111100011','22222222200022'] and all(e['categorie']=='agence_societe' for e in soc)
assert [e['siret'] for e in ei]==['33333333300033'] and ei[0]['categorie']=='agence_individuel' and ei[0]['nom'] is None
assert [e['categorie'] for e in chr_]==['restaurant']
# écriture dans un fichier de travail, deux passages, puis lire_sites marque « fonds », puis ré-import conserve le suffixe
base=os.path.join(d,'w.db')
if os.path.exists(base): os.remove(base)
db=sqlite3.connect(base)
for f in sorted(glob.glob('d1/000[1-6]*.sql')): db.executescript(open(f).read())
db.commit()
os.environ.update(BASE_FICHIER=base, CIBLE='agence', ENTREPRENEURS='societes', APERCU='non')
imp.main()
os.environ['ENTREPRENEURS']='individuels'; imp.main()
print(db.execute("select siret,categorie,cible,actif from etablissements order by siret").fetchall())
assert db.execute("select count(*) from etablissements where cible='agence' and actif=1").fetchone()[0]==3
db.execute("update etablissements set categorie=categorie||'_fonds' where siret='11111111100011'"); db.commit()
os.environ['ENTREPRENEURS']='societes'; imp.main()
cats=dict(db.execute("select siret,categorie from etablissements").fetchall())
assert cats['11111111100011']=='agence_societe_fonds', cats
# un ré-import de sociétés ne ferme pas l'entrepreneur individuel
assert db.execute("select actif from etablissements where siret='33333333300033'").fetchone()[0]==1
print("OK import agences")
