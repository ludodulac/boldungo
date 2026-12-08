"""Generate offline 3-angle comparisons with an explicit abstention."""
import json
from pathlib import Path


def generate(questions, output):
    # JSON is a data island; path names are encoded client-side for attributes.
    data = json.dumps(questions, ensure_ascii=False).replace("<", "\\u003c")
    html = '''<!doctype html><html lang="fr"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>BOLDÜNGO · Choisir un volume</title>
<style>
*{box-sizing:border-box}body{max-width:62rem;background:#edf2f5;color:#182b3a;margin:auto;padding:1rem;font:16px/1.45 system-ui}
h1,h2{line-height:1.15}section{border:1px solid #acbfcb;background:white;border-radius:12px;padding:1rem;margin:1rem 0}
.grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:.65rem}
img{width:100%;display:block;border-radius:5px;background:#d3dce2}
button,a{display:inline-flex;align-items:center;min-height:44px;padding:.4rem .8rem;margin:.25rem .25rem .25rem 0;border-radius:7px}
button{color:#fff;background:#23485d;border:1px solid #23485d;font:inherit;cursor:pointer}
button[aria-pressed=true]{background:#166448;box-shadow:0 0 0 2px #c5f8df}
a{color:#153b52}p{max-width:62ch}.choice{width:100%;justify-content:center;text-align:center}
@media(max-width:420px){body{padding:.5rem}section{padding:.6rem}button,a{padding:.35rem .55rem}}
</style>
<h1>Choisir entre deux maquettes</h1>
<p>Deux hypothèses restent plausibles. Les vues changent ensemble. Les fichiers OBJ sont éditables. Une réponse téléchargée reste sur ton appareil : elle ne modifie aucune maquette toute seule.</p>
<main></main><button id="save">Télécharger mes réponses</button>
<script type="application/json" id="data">'''+data+'''</script>
<script>
const readings=JSON.parse(document.getElementById("data").textContent);
const answers={};const main=document.querySelector("main");
function add(parent,k,t){const e=document.createElement(k);if(t)e.textContent=t;parent.append(e);return e}
for(const q of readings){
 const section=add(main,"section");add(section,"h2",q.label);add(section,"p",q.prompt);
 const angles=add(section,"div"),grid=add(section,"div");grid.className="grid";
 const images=[], choices=[];
 q.options.forEach(o=>{
   const tile=add(grid,"div");add(tile,"h3",o.label);
   const img=add(tile,"img");img.alt=o.label;images.push(img);
   const btn=add(tile,"button","Choisir "+o.label);btn.className="choice";
   btn.setAttribute("aria-pressed","false");choices.push(btn);
   const link=add(tile,"a","Fichier OBJ");link.href=o.obj;link.download="";
   btn.onclick=()=>choose(o.id,btn)
 });
 function change(i,b){angles.querySelectorAll("button").forEach(x=>x.setAttribute("aria-pressed",x===b));images.forEach((img,j)=>img.src=q.options[j].images[i])}
 q.views.forEach((v,i)=>{const a=add(angles,"button",v);a.onclick=()=>change(i,a);a.setAttribute("aria-pressed","false")});
 change(0,angles.firstChild);
 const abstention=add(section,"button","Je ne sais pas");abstention.setAttribute("aria-pressed","false");
 const status=add(section,"p","Aucune réponse");status.setAttribute("aria-live","polite")
 function choose(id,b){answers[q.id]={building:q.id,property:q.property,choice:id};for(const x of [...choices,abstention])x.setAttribute("aria-pressed",x===b);status.textContent=id===null?"Aucun changement demandé.":"Sélection enregistrée pour l’export."}
 abstention.onclick=()=>choose(null,abstention);
}
document.getElementById("save").onclick=()=>{
 const a=document.createElement("a");
 a.href=URL.createObjectURL(new Blob([JSON.stringify({schema:"boldungo-whole-house-choice.v1",answers:Object.values(answers)},null,2)],{type:"application/json"}));
 a.download="boldungo-choix.json";a.click();setTimeout(()=>URL.revokeObjectURL(a.href),2000);
};
</script></html>'''
    Path(output).write_text(html, encoding="utf-8")
