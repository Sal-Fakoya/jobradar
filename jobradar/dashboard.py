"""Render the dashboard: one self-contained HTML file (docs/index.html)."""
from __future__ import annotations

import json
from pathlib import Path

from datetime import datetime, timezone

from .store import now


def posted_date(posted, first_seen: str) -> str:
    """When the company posted the role, as UTC ISO. Falls back to first_seen when the
    board gives no usable date, and never returns a date later than first_seen."""
    try:
        d = datetime.fromisoformat(str(posted).strip().replace("Z", "+00:00"))
        if d.tzinfo is None:
            d = d.replace(tzinfo=timezone.utc)
        iso = d.astimezone(timezone.utc).replace(microsecond=0).isoformat()
        return min(iso, first_seen)
    except (TypeError, ValueError):
        return first_seen

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Job Radar</title>
<style>
:root{--bg:#f6f5f1;--card:#fff;--ink:#16181d;--mute:#6b6f7a;--line:#e4e2dc;--acc:#1f5eff;--good:#0f7b4b;--warn:#b55d00;--chip:#eeede8}
@media (prefers-color-scheme:dark){:root{--bg:#111316;--card:#1a1d22;--ink:#eceae4;--mute:#9a9ea8;--line:#2a2e35;--acc:#7da2ff;--good:#4fcf95;--warn:#f0a04b;--chip:#252930}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.45 ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}
header{padding:22px 20px 8px;max-width:1100px;margin:auto}h1{font-size:22px;margin:0 0 2px;letter-spacing:-.01em}
.sub{color:var(--mute);font-size:13px}
.stats{display:flex;gap:10px;flex-wrap:wrap;margin:14px 0 4px}.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:8px 12px}
.stat b{display:block;font-size:20px}.stat span{font-size:12px;color:var(--mute)}
.bar{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.controls{max-width:1100px;margin:auto;padding:10px 20px;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
input,select,button{font:inherit;color:inherit;background:var(--card);border:1px solid var(--line);border-radius:8px;padding:7px 10px}
input[type=search]{flex:1 1 220px}button{cursor:pointer}
.chips{display:flex;flex-wrap:wrap;gap:6px;max-width:1100px;margin:auto;padding:0 20px 10px}
.chip{border-radius:999px;padding:4px 11px;font-size:13px;background:var(--chip);border:1px solid transparent;cursor:pointer;user-select:none}
.chip.on{background:var(--acc);color:#fff}
main{max-width:1100px;margin:auto;padding:12px 20px 60px}
.job{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:10px;display:grid;grid-template-columns:56px 1fr auto;gap:14px;align-items:start}
.score{width:56px;height:56px;border-radius:12px;display:grid;place-items:center;font-weight:700;font-size:18px;background:var(--chip)}
.score.hi{color:var(--good)}.score.mid{color:var(--warn)}.score.lo{color:var(--mute)}
.t{font-weight:600;font-size:16px;color:var(--ink);text-decoration:none}.t:hover{color:var(--acc)}
.meta{color:var(--mute);font-size:13px;margin-top:2px}
.tags{display:flex;flex-wrap:wrap;gap:5px;margin-top:7px}.tag{font-size:12px;padding:2px 8px;border-radius:6px;background:var(--chip)}
.tag.new{background:var(--good);color:#fff}.tag.term{border:1px solid var(--acc);background:transparent;color:var(--acc)}
details{margin-top:8px;font-size:13px}summary{cursor:pointer;color:var(--mute)}
.sk{margin:6px 0}.sk b{font-weight:600}.have{color:var(--good)}.gap{color:var(--warn)}
.snip{color:var(--mute);white-space:pre-line;max-height:160px;overflow:auto;margin-top:6px}
.right{display:flex;flex-direction:column;gap:6px;align-items:flex-end}
.right select{font-size:13px;padding:5px 8px}.when{font-size:12px;color:var(--mute);white-space:nowrap}
.ct{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.ct a{font-size:12px;padding:4px 9px;border-radius:7px;border:1px solid var(--line);color:var(--ink);text-decoration:none}.ct a:hover{border-color:var(--acc);color:var(--acc)}
.pb{border-left:3px solid var(--acc);padding:4px 0 4px 12px;margin:10px 0}.pb h4{margin:10px 0 4px;font-size:13px}.pb ul{margin:4px 0;padding-left:18px}
.msg{background:var(--chip);border-radius:8px;padding:8px 10px;white-space:pre-wrap}.copy{font-size:12px;padding:3px 8px;margin-top:4px}
.tag.ai{background:var(--acc);color:#fff}
.empty{text-align:center;color:var(--mute);padding:40px}
@media (max-width:640px){.job{grid-template-columns:44px 1fr}.score{width:44px;height:44px;font-size:15px}.right{grid-column:1/-1;flex-direction:row;justify-content:space-between;align-items:center}}
</style></head><body>
<header><h1>Job Radar</h1>
<div class="sub">Pulled directly from company career boards. Updated __UPDATED__ UTC. __BOARDS__ boards watched.</div>
<div class="stats" id="stats"></div></header>
<div class="bar"><div class="controls">
<input type="search" id="q" placeholder="Search title, company, location, skills">
<select id="kind"><option value="">All types</option><option>Internship</option><option>Co-op</option><option>Research</option></select>
<select id="term"><option value="">Any term</option></select>
<select id="age"><option value="9999">Posted any time</option><option value="1">Posted today</option><option value="3" selected>Posted last 3 days</option><option value="7">Posted last 7 days</option><option value="30">Posted last 30 days</option></select>
<select id="status"><option value="">Any status</option><option value="none">Not started</option><option>Saved</option><option>Applied</option><option>OA</option><option>Interview</option><option>Offer</option><option>Rejected</option><option value="hide">Hide applied+</option></select>
<select id="sort"><option value="new">Newest first</option><option value="score">Best match</option><option value="company">Company</option></select>
<label style="font-size:13px"><input type="checkbox" id="us" checked> US / remote</label>
<button id="csv">Export tracker</button>
</div><div class="chips" id="cats"></div></div>
<main id="list"></main>
<script>
const JOBS=__DATA__;const SCHOOL=__SCHOOL__;
const CATS=["ML / AI","Data Science","Data Analytics","Business Analytics","Software Engineering","Research"];
const STATUSES=["","Saved","Applied","OA","Interview","Offer","Rejected"];
let track={};try{track=JSON.parse(localStorage.getItem("jr-track")||"{}")}catch(e){}
function save(){try{localStorage.setItem("jr-track",JSON.stringify(track))}catch(e){}}
let catOn=new Set(CATS);
const $=id=>document.getElementById(id);
const terms=[...new Set(JOBS.flatMap(j=>j.terms))].sort((a,b)=>a.slice(-4)-b.slice(-4)||["Spring","Summer","Fall","Winter"].indexOf(a.split(" ")[0])-["Spring","Summer","Fall","Winter"].indexOf(b.split(" ")[0]));
terms.forEach(t=>$("term").insertAdjacentHTML("beforeend",`<option>${t}</option>`));
$("term").insertAdjacentHTML("beforeend",`<option value="__none">Not stated</option>`);
CATS.forEach(c=>{const el=document.createElement("span");el.className="chip on";el.textContent=c;el.onclick=()=>{catOn.has(c)?catOn.delete(c):catOn.add(c);el.classList.toggle("on");render()};$("cats").appendChild(el)});
const esc=s=>(s||"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const days=iso=>(Date.now()-new Date(iso))/864e5;
function ago(iso){const d=days(iso);if(d<1/24)return "just now";if(d<1)return Math.round(d*24)+"h ago";return Math.round(d)+"d ago"}
function links(j){
 const li=k=>"https://www.linkedin.com/search/results/people/?keywords="+encodeURIComponent(k);
 const g=k=>"https://www.google.com/search?q="+encodeURIComponent(k);
 const role={"ML / AI":"machine learning","Data Science":"data science","Data Analytics":"analytics","Business Analytics":"analytics","Software Engineering":"software engineering","Research":"research"}[j.category];
 return [["Alumni at "+j.company,li(j.company+" "+SCHOOL)],["University recruiters",li(j.company+" university recruiter")],
  ["Hiring team",li(j.company+" "+role+" manager")],["Current interns",li(j.company+" "+role+" intern")],
  ["Recruiter via Google",g(`site:linkedin.com/in "${j.company}" ("university recruiter" OR "campus recruiter" OR "early careers")`)],
  ["Interview reports",g(`"${j.company}" ${role} intern interview questions (glassdoor OR reddit)`)]]
  .map(([t,u])=>`<a href="${u}" target="_blank" rel="noopener">${esc(t)}</a>`).join("");
}
function pbHTML(p){if(!p)return "";const li=a=>`<ul>${(a||[]).map(x=>`<li>${esc(typeof x==="string"?x:`${x.gap}: ${x.fix}`)}</li>`).join("")}</ul>`;
 return `<div class="pb"><h4>Why you fit</h4><div>${esc(p.fit)}</div><h4>Gaps to fix</h4>${li(p.gaps)}<h4>Tailored resume bullets</h4>${li(p.bullets)}
 <h4>ATS keywords</h4><div>${esc((p.keywords||[]).join(", "))}</div><h4>Likely interview questions</h4>${li(p.questions)}
 <h4>Outreach message</h4><div class="msg">${esc(p.outreach)}</div><button class="copy" data-copy="${esc(p.outreach)}">Copy message</button></div>`}
function render(){
 const q=$("q").value.toLowerCase().trim(),k=$("kind").value,t=$("term").value,age=+$("age").value,st=$("status").value,us=$("us").checked;
 let r=JOBS.filter(j=>catOn.has(j.category)&&(!k||j.kind===k)&&(!us||j.us)&&days(j.date)<=age
  &&(!t||(t==="__none"?!j.terms.length:j.terms.includes(t)))
  &&(!q||(j.title+" "+j.company+" "+j.location+" "+j.matched.join(" ")+" "+j.missing.join(" ")).toLowerCase().includes(q)));
 r=r.filter(j=>{const s=track[j.uid]||"";if(!st)return true;if(st==="none")return !s;if(st==="hide")return !["Applied","OA","Interview","Offer","Rejected"].includes(s);return s===st});
 const s=$("sort").value;
 r.sort(s==="score"?(a,b)=>b.score-a.score:s==="company"?(a,b)=>a.company.localeCompare(b.company):(a,b)=>b.date.localeCompare(a.date));
 const shown=r.slice(0,400);
 $("list").innerHTML=shown.length?shown.map(j=>{
  const cls=j.score>=60?"hi":j.score>=40?"mid":"lo";
  return `<div class="job"><div class="score ${cls}" title="Resume match">${Math.round(j.score)}</div>
  <div><a class="t" href="${esc(j.url)}" target="_blank" rel="noopener">${esc(j.title)}</a>
  <div class="meta">${esc(j.company)} · ${esc(j.location||"Location not listed")}</div>
  <div class="tags">${days(j.first_seen)<1?'<span class="tag new">New</span>':""}${j.playbook?'<span class="tag ai">Playbook</span>':""}<span class="tag">${j.kind}</span><span class="tag">${j.category}</span>${j.terms.map(x=>`<span class="tag term">${x}</span>`).join("")}</div>
  <details><summary>${j.playbook?"Playbook, contacts and skills":"Contacts, skills and description"}</summary>
  <div class="ct">${links(j)}</div>${pbHTML(j.playbook)}
  <div class="sk"><b>You have:</b> <span class="have">${j.matched.join(", ")||"none detected"}</span></div>
  <div class="sk"><b>Gaps:</b> <span class="gap">${j.missing.join(", ")||"none detected"}</span></div>
  <div class="snip">${esc(j.snippet)}</div></details></div>
  <div class="right"><span class="when" title="Posted ${j.date.slice(0,10)}, first seen by Job Radar ${j.first_seen.slice(0,10)}">posted ${ago(j.date)}</span>
  <select data-uid="${esc(j.uid)}">${STATUSES.map(x=>`<option ${track[j.uid]===x?"selected":""} value="${x}">${x||"Track..."}</option>`).join("")}</select></div></div>`}).join("")
  +(r.length>400?`<div class="empty">Showing 400 of ${r.length}. Narrow the filters to see more.</div>`:"")
  :'<div class="empty">No jobs match these filters.</div>';
 document.querySelectorAll("button[data-copy]").forEach(b=>b.onclick=()=>{navigator.clipboard?.writeText(b.dataset.copy);b.textContent="Copied"});
 document.querySelectorAll("select[data-uid]").forEach(el=>el.onchange=()=>{track[el.dataset.uid]=el.value;if(!el.value)delete track[el.dataset.uid];save();stats()});
 stats(r.length);
}
function stats(n){
 const applied=Object.values(track).filter(s=>s&&s!=="Saved").length;
 const today=JOBS.filter(j=>days(j.first_seen)<1).length;
 $("stats").innerHTML=[[JOBS.length,"open roles"],[today,"new today"],[n??"",'matching filters'],[applied,"applied"]].map(([b,s])=>`<div class="stat"><b>${b}</b><span>${s}</span></div>`).join("");
}
$("csv").onclick=()=>{const rows=[["Company","Title","Status","Score","URL"]];JOBS.forEach(j=>{if(track[j.uid])rows.push([j.company,j.title,track[j.uid],j.score,j.url])});
 const csv=rows.map(r=>r.map(x=>`"${String(x).replace(/"/g,'""')}"`).join(",")).join("\n");
 const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.download="applications.csv";a.click()};
["q","kind","term","age","status","sort","us"].forEach(id=>$(id).addEventListener("input",render));
render();
</script></body></html>
"""


def render(con, out_path: str, boards: int, cfg: dict | None = None):
    has_pb = "playbook" in {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    if not boards:
        r = con.execute("SELECT boards FROM runs ORDER BY started DESC LIMIT 1").fetchone()
        boards = r[0] if r else 0
    school = ((cfg or {}).get("contacts") or {}).get("school", "")
    rows = con.execute(
        "SELECT * FROM jobs WHERE active=1 ORDER BY first_seen DESC").fetchall()
    data = []
    for r in rows:
        desc = (r["description"] or "").strip()
        data.append({
            "uid": r["uid"], "company": r["company"], "title": r["title"], "location": r["location"],
            "url": r["url"], "kind": r["kind"], "category": r["category"],
            "terms": json.loads(r["terms"] or "[]"), "us": bool(r["us"]),
            "score": r["score"] or 0, "matched": json.loads(r["matched"] or "[]"),
            "missing": json.loads(r["missing"] or "[]"), "first_seen": r["first_seen"],
            "date": posted_date(r["posted"], r["first_seen"]),
            "playbook": json.loads(r["playbook"]) if has_pb and r["playbook"] else None,
            "snippet": desc[:700] + ("..." if len(desc) > 700 else ""),
        })
    html = (TEMPLATE.replace("__DATA__", json.dumps(data).replace("</", "<\\/"))
            .replace("__UPDATED__", now()[:16].replace("T", " "))
            .replace("__BOARDS__", f"{boards:,}").replace("__SCHOOL__", json.dumps(school)))
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    Path(out_path).write_text(html, encoding="utf-8")
    return len(data)


if __name__ == "__main__":
    # Rebuild the dashboard from the saved database without scanning:  python -m jobradar.dashboard
    import tomllib
    from . import store
    root = Path(__file__).resolve().parent.parent
    cfg = tomllib.loads((root / "config.toml").read_text())
    con = store.connect(str(root / cfg["paths"]["database"]), readonly=True)
    print("dashboard rebuilt with", render(con, str(root / cfg["paths"]["dashboard"]), 0, cfg), "roles")
