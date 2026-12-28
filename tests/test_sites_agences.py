# Lecture des sites d'agences, drapeau « fonds de commerce » : python3 -I tests/test_sites_agences.py
import asyncio, http.server, os, sys, tempfile, threading
import httpx
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')); sys.path.insert(0, 'scripts')
racine = tempfile.mkdtemp()
for chemin, texte in {
    'a/index.html': '<a href="/a/nos-fonds-de-commerce.html">Fonds</a> <a href="/a/contact.html">Contact</a>',
    'a/nos-fonds-de-commerce.html': 'Nous cédons des restaurants : cession de fonds. agence.a@gmail.com',
    'a/contact.html': 'agence.a@gmail.com',
    'b/index.html': '<a href="/b/contact.html">Contact</a> Location et vente de maisons',
    'b/contact.html': 'agence.b@gmail.com'}.items():
    os.makedirs(os.path.dirname(os.path.join(racine, chemin)), exist_ok=True)
    open(os.path.join(racine, chemin), 'w').write('<html><body>' + texte + '</body></html>')
serveur = http.server.ThreadingHTTPServer(('127.0.0.1', 8765), lambda *a, **k: http.server.SimpleHTTPRequestHandler(*a, directory=racine, **k))
threading.Thread(target=serveur.serve_forever, daemon=True).start()
import lire_sites as L
async def main():
    async with httpx.AsyncClient(follow_redirects=True,timeout=10) as c:
        a=await L.lire_site(c,{"siret":"1","site_web":"http://127.0.0.1:8765/a/","nom":"A","raison_sociale":"A","categorie":"agence_societe"})
        b=await L.lire_site(c,{"siret":"2","site_web":"http://127.0.0.1:8765/b/","nom":"B","raison_sociale":"B","categorie":"agence_societe"})
        r=await L.lire_site(c,{"siret":"3","site_web":"http://127.0.0.1:8765/a/","nom":"R","raison_sociale":"R","categorie":"restaurant"})
    print(a["fonds"],list(a["emails"]),"|",b["fonds"],list(b["emails"]),"|",r["fonds"])
    assert a["fonds"] and not b["fonds"] and not r["fonds"] and "agence.a@gmail.com" in a["emails"]
    print("OK sites")
asyncio.run(main())
