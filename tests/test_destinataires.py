# Tirage des destinataires sans tri aléatoire de toute la cible : python3 -I tests/test_destinataires.py
import glob, os, sqlite3, sys, tempfile
CHEMIN = os.path.join(tempfile.mkdtemp(), 'd.db')
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
db=sqlite3.connect(CHEMIN)
for f in sorted(glob.glob('d1/000[1-6]*.sql')): db.executescript(open(f).read())
def req(t,skip): return [r[1] for r in db.execute(f"pragma table_info({t})") if r[3] and r[4] is None and r[1] not in skip]
re_,rm,rs=req('etablissements',()),req('emails',('email',)),req('email_sources',('email','siret'))
for i in range(40):
    siret=f"{10**13+i*977777777:014d}"; em=f"contact{i}@ex{i}.fr"
    d={'siret':siret,'siren':siret[:9],'nom':f"E{i}",'naf':'5610A','commune':'Paris','departement':'75','categorie':'restaurant','cible':'chr','actif':1}
    for k in re_: d.setdefault(k,'x')
    db.execute(f"insert into etablissements ({','.join(d)}) values ({','.join('?'*len(d))})",list(d.values()))
    m={'email':em,'statut':'valide','type':'generique'}
    for k in rm: m.setdefault(k,'x')
    db.execute(f"insert into emails ({','.join(m)}) values ({','.join('?'*len(m))})",list(m.values()))
    s={'email':em,'siret':siret,'source':'site'}
    for k in rs: s.setdefault(k,'x')
    db.execute(f"insert into email_sources ({','.join(s)}) values ({','.join('?'*len(s))})",list(s.values()))
    if i%2==0: db.execute("insert into verifications (email,resultat,tache,verifie_le) values (?,?,?,?)",(em,"safe","1","2026-12-01"))
db.commit()
sys.path.insert(0,'scripts')
import envoyer
from commun import Fichier
d1=Fichier(CHEMIN)
c={"zone":None,"categories":None,"cible":"chr","nominatifs":0,"objet":"","contenu_html":"","contenu_texte":""}
for n in (2,3):
    r=envoyer.destinataires(d1,c,n)
    print(n,len(r),[x["email"] for x in r])
    assert len(r)==n and all(int(x["email"][7:].split("@")[0])%2==0 for x in r)
db.execute("update emails set statut='invalide' where email not like 'contact0@%'"); db.commit()
r=envoyer.destinataires(d1,c,3); print("pool=1:",[x["email"] for x in r]); assert len(r)==1
print("OK")
