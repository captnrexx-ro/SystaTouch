// SystaTouch live card. Only the server defines valid destinations.
class SystaTouchDisplay extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this.generation = 0;
    this.mode = "idle";
    this.drop = () => this.stop("Verbindung getrennt");
  }
  setConfig(config) {
    this.config = config;
    this.weeks = {};
    this.activeProgram = null;
    this.render();
  }
  set hass(hass) {
    if (this.ha?.connection !== hass.connection && this.active) this.drop();
    const update = this.ha?.user?.is_admin !== hass.user?.is_admin;
    const mode = hass.states?.["sensor.systatouch_heizkreis_betriebsart"]?.state;
    const changed = mode !== this.ha?.states?.["sensor.systatouch_heizkreis_betriebsart"]?.state;
    if (changed && !this.config?.entry_id) this.activeProgram = mode;
    const matches = Object.values(hass.states || {}).filter(s => s.attributes?.diagnostic_entry &&
      (!this.config?.entry_id || this.config.entry_id === s.attributes.diagnostic_entry));
    const demand = matches.length === 1 ? matches[0] : null;
    const refreshed = demand !== this.demand;
    this.demand = demand;
    this.ha = hass;
    if (!hass.user?.is_admin) this.weeks = {};
    if (update || changed || refreshed) this.render();
  }
  connectedCallback() { this.render(); }
  disconnectedCallback() { this.stop(); }
  getCardSize() { return 7; }
  async start(explore=false, week) {
    if (!this.active) this.requestedWeek = week;
    if (this.active) return;
    this.active = true;
    this.exploring=explore;
    const generation = ++this.generation;
    this.diag = this.page = null;
    this.menu = null;
    this.mode = "starting";
    this.message = "";
    this.render();
    const conn = this.ha.connection;
    conn.addEventListener("disconnected", this.drop);
    try {
      const unsub = await conn.subscribeMessage(event => {
        if (generation !== this.generation) return;
        if (event.state === "week" && week && event.kind === week) {
          if (week.startsWith("heat")) this.activeProgram = event.active;
          this.weeks[week] = {rows:event.rows, stamp:new Date().toLocaleString("de-DE",{dateStyle:"short",timeStyle:"short"})};
          this.stop();
          this.shadowRoot.getElementById("plan-"+week)?.scrollIntoView({block:"nearest"});
          return;
        }
        if (event.menu) this.menu = event.menu;
        if (event.diagnostic) this.diag = event.diagnostic;
        if (event.state === "unknown") {
          this.stop(event.stable ? "Unbekannte Struktur erkannt · Diagnose verfügbar" : "Seite nicht vollständig erkannt · Diagnose verfügbar");
          return;
        }
        if (event.state === "page" || event.state === "explore") {
          this.page = event;
          this.mode = "page";
          this.message = "";
        } else if (["starting","loading"].includes(event.state)) {
          this.mode = event.state;
        } else {
          this.stop(({busy:"Display belegt. Bitte später erneut versuchen.",
            expired:"Sitzung automatisch beendet",timeout:"Keine Antwort vom Regler",
            incomplete:"Wochenprogramm nicht vollständig lesbar",
            failed:week?"Programm nicht lesbar. Bitte später erneut versuchen.":"Verbindung zum Regler fehlgeschlagen"})[event.state] || "Sitzung beendet");
          return;
        }
        this.render();
      }, {type:"systatouch/display",explore,week,entry_id:this.config.entry_id}, {resubscribe:false});
      if (generation !== this.generation) await unsub();
      else this.unsubscribe = unsub;
    } catch (error) {
      if (generation === this.generation) this.stop(error.message || "Display nicht verfügbar");
    }
  }
  stop(message="") {
    ++this.generation;
    this.active = false;
    this.mode = "idle";
    this.page = null;
    this.message = message;
    this.ha?.connection.removeEventListener("disconnected",this.drop);
    const unsub = this.unsubscribe;
    this.unsubscribe = null;
    if (unsub) Promise.resolve(unsub()).catch(()=>{});
    if (!message) { this.diag = null; this.menu = null; }
    this.render();
  }
  async navigate(target) {
    if (this.mode !== "page") return;
    const generation = this.generation;
    const {revision,subscription} = this.page;
    this.mode = "loading";
    this.render();
    try {
      await this.ha.callWS({type:"systatouch/navigate",entry_id:this.config.entry_id,
        subscription,revision,target:Number(target)});
    } catch (error) {
      if (generation === this.generation) this.stop(error.message || "Seitenwechsel fehlgeschlagen");
    }
  }
  tree(page,card,title,el) {
    if (!this.menu) return;
    const groups = this.menu.groups;
    const branch = groups.find(g=>g.some(([id])=>id===page.page_id));
    const trail = el("div",title.parentNode,undefined,"trail");
    title.before(trail);
    const item = (parent,id,name,current) => {
      const enabled = Object.hasOwn(page.choices,id);
      const n = el(enabled?"button":"span",parent,name);
      if (enabled) n.onclick=()=>this.navigate(id);
      if (current) n.setAttribute("aria-current","page");
      return n;
    };
    if (branch) {
      item(trail,5,"Menü");
      if (branch[0][0]!==page.page_id) {
        el("span",trail,"›");
        item(trail,...branch[0]);
      }
      el("span",trail,"›");
      item(trail,page.page_id,page.title,true);
      title.hidden=true;
    }
    const box=el("details",card,undefined,"tree");
    card.querySelector("footer").after(box);
    box.open=!!this.treeOpen;
    box.ontoggle=()=>{if(box.isConnected)this.treeOpen=box.open;};
    el("summary",box,"Menübaum");
    el("div",box,"● Unterstützt  ·  ◆ Erkundet  ·  🔒 Gesperrt","legend");
    const line=(parent,[id,name],top=false)=>{
      const current=id===page.page_id;
      const row=el("div",parent,undefined,"node"+(top?" top":"")+(current?" here":""));
      this.marker(row,"●",el);
      item(row,id,name,current);
      if(current) el("b",row,"Hier");
    };
    line(box,[5,"Menü"],true);
    for(const group of groups){
      const list=el("div",box,undefined,"branch");
      line(list,group[0],true);
      group.slice(1).forEach(entry=>line(list,entry));
    }
    const extras=this.menu.extras || [];
    if(extras.length) {
      el("div",box,"Aus der Erkundung","subhead");
      for(const {parent,name,locked} of extras) {
        const row=el("div",box,undefined,"node extra");
        this.marker(row,locked?"🔒":"◆",el);
        el("span",row,parent ? parent+" › "+name : name);
      }
    }
    this.discoveries(box,el);
  }
  marker(parent,symbol,el) {
    const label={"●":"Von SystaTouch unterstützt","◆":"Durch Erkundung entdeckt","🔒":"Erkannt, nicht freigegeben"}[symbol];
    const mark=el("span",parent,symbol,"mark");
    mark.title=label;
    mark.setAttribute("role","img");
    mark.setAttribute("aria-label",label);
  }
  discoveries(box,el) {
    if (!this.menu?.discovered.length) return;
    const area=el("div",box,undefined,"discoveries");
    el("strong",area,"Neu entdeckt");
    el("div",area,"Unbekannte Seiten auf dem Weg zum Ziel. Nur zur Diagnose.","legend");
    for(const entry of this.menu.discovered){
      const detail=el("details",area);
      el("summary",detail,"🔒 "+entry.target+" · Schritt "+entry.step+" · "+entry.fields.length+" Felder");
      el("pre",detail,JSON.stringify(entry,null,2));
    }
  }

  inventory(card,el) {
    if (!this.menu?.explored?.length) return;
    const box=el("details",card,undefined,"tree");
    el("summary",box,"Erkundete Seiten · "+this.menu.explored.length);
    el("p",box,"Nur Strukturdaten. Die Beschriftungen im Export stammen aus einer festen Wortliste.","legend");
    for(const entry of this.menu.explored){
      const detail=el("details",box);
      const names=[...new Set(entry.structure.names.map(x=>x[2]))].join(" · ");
      const normal=entry.path.join("/") === "Kessel/Untermenü/Zähler" || !entry.path.length || (entry.path.length===1 && this.menu.groups.some(g=>g[0][1]===entry.path[0]));
      el("summary",detail,(normal?"● ":"◆ ")+["Menü",...entry.path].join(" › "));
      if(names)el("div",detail,names,"legend");
      el("pre",detail,JSON.stringify(entry.structure,null,2));
    }
    const a=el("a",box,"Erkundung als JSON speichern");
    a.download="SystaTouch-Erkundung.json";
    a.href="data:application/json;charset=utf-8,"+encodeURIComponent(JSON.stringify({schema:1,pages:this.menu.explored},null,2));
  }
  explorer(page,card,title,values,nav,el,btn) {
    title.textContent=["Menü",...page.path.filter(x=>x!=="Weiter")].join(" › ");
    const n=page.path.filter(x=>x==="Weiter").length;
    if(n)title.textContent+=" · Seite "+(1+n);
    if(page.notice)el("p",values,page.notice);
    for(const [id,label] of Object.entries(page.choices)){
      btn(nav,label,()=>this.navigate(id), Number(id)===1?"primary":"");
    }
    if(!nav.children.length)el("p",values,"Keine geprüfte Navigation. Bitte die Diagnose prüfen und trennen.");
    const panel=el("div",card,undefined,"inspect");
    el("strong",panel,"Auf dem Regler");
    el("div",panel,"Nur hier sichtbar. Ungeprüfte Tasten bleiben gesperrt.","legend");
    const safe=new Set(Object.values(page.choices));
    for(const [x,y,text] of page.rows){
      const row=el("div",panel,undefined,"field");
      el("span",row,x+" / "+y);
      const name=el("div",row,text);
      if(!safe.has(text) && ((x===46 && y>=53 && y<=189) || ([107,208].includes(y) && !page.path.length && !["Heiz-","Warm-"].includes(text)))){
        name.className="blocked";
        el("small",name," 🔒 gesperrt");
      }
    }
    const other=page.diagnostic.buttons.filter(([id])=>!page.used.includes(id));
    if(other.length){
      const detail=el("details",panel);
      el("summary",detail,"🔒 Nicht bedienbare Tasten · "+other.length);
      for(const [id,x,y,r,b] of other)el("div",detail,"🔒 Taste "+id+" · ("+x+", "+y+") – ("+r+", "+b+")","legend");
    }
    this.inventory(card,el);
  }

  programs(card,el) {
    const clock = m => [Math.floor(m/60),m%60].map(n=>String(n).padStart(2,"0")).join(":");
    const box = el("div",card,undefined,"plans");
    el("h3",box,"Wochenprogramme");
    el("small",box,"Einzeln vom Regler lesen · Die Auswahl ändert das aktive Programm nicht.");
    for (const [kind,label] of Object.entries({heat:"Heizzeitprogramm 1",heat2:"Heizzeitprogramm 2",heat3:"Heizzeitprogramm 3",water:"Warmwasser",pump:"Zirkulation"})) {
      const plan=this.weeks[kind];
      const row=el("div",box,undefined,"row");
      row.id="plan-"+kind;
      const heading=el("b",row,label);
      if (kind.startsWith("heat") && this.activeProgram===label) {
        row.classList.add("running");
        el("span",heading,"Aktiv","badge");
      }
      const read=el("button",row,plan?"Neu lesen":"Lesen");
      read.setAttribute("aria-label",label+" lesen");
      read.onclick=()=>this.start(false,kind);
      if (!plan) continue;
      el("small",box,"Gelesen am "+plan.stamp);
      for (const {days,segments} of plan.rows) {
        el("div",box,days.join(" · "),"days");
        const track=el("div",box,undefined,"track");
        track.setAttribute("aria-hidden","true");
        const list=el("div",box,undefined,"switches");
        const colors={Normal:"normal",Komfort:"comfort",Absenken:"reduced",Gesperrt:"blockedTime",Freigabe:"normal"};
        for (const [from,to,level] of segments) {
          const mode=kind==="pump"?(level?"Freigabe":"Gesperrt"):level;
          const bar=el("div",track,undefined,colors[mode]);
          bar.style.width=((to-from)/14.4)+"%";
          const line=el("div",list,undefined,"slot");
          el("span",line,clock(from)+"–"+clock(to));
          const key=el("span",line,undefined,"key");
          el("i",key,undefined,colors[mode]);
          el("span",key,mode);
        }
        const axis=el("div",box,undefined,"axis");
        for (const hour of ["00","06","12","18","24"]) el("span",axis,hour);
        box.append(list);
      }
    }

  }
  render() {
    const root = this.shadowRoot;
    root.innerHTML = `<style>
      :host{display:block}ha-card{padding:16px;display:block}
      header,footer,.row{display:flex;align-items:center;justify-content:space-between;gap:8px}
      header{margin-bottom:14px;font-size:19px;font-weight:600}
      small{font-size:12px;color:var(--secondary-text-color);font-weight:500}
      section{border-radius:15px;background:#103d40;color:#effff9;padding:18px}
      .eyebrow{font-size:11px;letter-spacing:1.6px;color:#92e5cc;font-weight:600}
      h2{font-size:clamp(20px,5vw,25px);line-height:1.25;margin:14px 0;overflow-wrap:anywhere}
      p{font-size:14px;line-height:1.5;margin:10px 0 16px;color:#d0e6e3}
      button{border:0;border-radius:10px;padding:12px 10px;min-height:44px;font:inherit;font-weight:500;cursor:pointer;background:#21585c;color:white;overflow-wrap:anywhere}
      button:hover,button:focus-visible{outline:2px solid #74d9bd;outline-offset:-2px}
      .primary{background:#a1efd4;color:#063735;width:100%;font-weight:600}
      nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));gap:7px}
      .row{padding:10px 0;border-top:1px solid #ffffff33;flex-wrap:wrap}
      strong{font-size:21px;color:#b1f5df;overflow-wrap:anywhere}
      footer{margin-top:8px}footer button{color:var(--primary-text-color);background:var(--secondary-background-color)}
      summary{cursor:pointer;padding:12px 0}pre{max-height:210px;overflow:auto;background:var(--secondary-background-color);padding:10px}
      .status{font-size:13px;color:var(--secondary-text-color);margin-top:10px}
      .trail{display:flex;flex-wrap:wrap;align-items:center;gap:6px;margin:12px 0;font-size:15px}
      .trail button,.node button{background:none;color:inherit;text-decoration:underline;text-underline-offset:3px;padding:4px 2px;min-height:36px;text-align:left}
      .trail button{color:#a1efd4}.trail [aria-current]{font-weight:600;font-size:18px}
      .tree{margin-top:12px;padding:0 12px 4px;border:1px solid #87999c66;border-radius:12px}
      .tree summary{font-weight:600}.legend{font-size:12px;color:var(--secondary-text-color);line-height:1.55}
      .branch{border-left:1px solid #889c9c66;margin-left:12px;padding-left:9px}
      .node{display:flex;align-items:center;gap:8px;min-height:31px;margin-left:18px;padding:0 7px;font-size:14px}
      .node.top{font-weight:600;margin-left:0;margin-top:5px}
      .subhead{margin:12px 0 4px;font-size:14px;font-weight:600}.node.extra{margin-left:0;overflow-wrap:anywhere}
      .mark{width:17px;text-align:center;flex-shrink:0}.here{background:#c9f3e5;color:#094b41;border-radius:7px;font-weight:600}
      .here b{margin-left:auto;font-size:11px;text-transform:uppercase;letter-spacing:1px}

      .discoveries{margin:12px 0;padding:12px;border-radius:10px;background:var(--secondary-background-color)}.discoveries strong{font-size:15px;color:var(--primary-text-color)}
      .inspect{margin:12px 0;padding:14px;border:1px solid #87999c66;border-radius:12px}
      .inspect strong{color:var(--primary-text-color);font-size:16px}
      .inspect .field{display:grid;grid-template-columns:78px 1fr;padding:8px 0;gap:6px;border-bottom:1px solid #87999c44;overflow-wrap:anywhere}
      .field span{font-size:12px;color:var(--secondary-text-color);font-variant-numeric:tabular-nums}
      .blocked{font-weight:bold;border-left:3px solid #d88c27;padding-left:7px}
      .tree a{display:block;color:var(--primary-color);padding:10px 0}.tree p.legend{color:var(--secondary-text-color)}
      .plans h3{margin:18px 0 4px}.plans .row{flex-wrap:wrap;margin-top:10px;border-top:1px solid var(--divider-color,#aaa5)}
      .plans button{padding:9px 10px;font-size:14px}.plans .row b{font-size:15px}.days{margin:12px 0 5px;font-weight:600;font-size:14px}
      .track{display:flex;height:13px;overflow:hidden;border-radius:4px}
      .normal{background:#148976}.comfort{background:#de7519}.reduced{background:#537dc6}.blockedTime{background:#81858e}
      .plans .running{border-left:3px solid #148976;padding-left:7px}
      .badge{display:inline-block;margin-left:5px;border-radius:9px;padding:2px 6px;font-size:11px;background:#a1efd4;color:#063735}
      .slot,.key{display:flex;align-items:center;gap:6px}
      .slot{justify-content:space-between;font-size:14px;line-height:1.55;font-variant-numeric:tabular-nums}
      .key i{height:9px;width:9px;border-radius:50%}.switches{margin:6px 0 16px}
      .axis{display:flex;justify-content:space-between;font-size:11px;color:var(--secondary-text-color);margin:2px 0}
      .times{font-variant-numeric:tabular-nums;font-size:14px;line-height:1.55;margin-bottom:10px}
    </style><ha-card><header>SystaTouch <small>0.11.0</small></header>
    <section><div class="eyebrow">COMPACT C · LESEMODUS</div><h2 aria-live="polite"></h2>
    <div id="values"></div><nav></nav></section><footer></footer></ha-card>`;
    const el = (tag,parent,text,cls) => {
      const node = document.createElement(tag);
      if (text !== undefined) node.textContent = text;
      if (cls) node.className = cls;
      parent.append(node);
      return node;
    };
    const btn = (parent,text,fn,cls) => {el("button",parent,text,cls).onclick=fn;};
    const card = root.querySelector("ha-card"), title=root.querySelector("h2");
    const nav=root.querySelector("nav"), values=root.querySelector("#values"), foot=root.querySelector("footer");
    if (!this.ha?.user?.is_admin) {
      title.textContent="Adminzugang erforderlich";
      return;
    }
    if (!this.active) {
      title.textContent="Virtuelles Display";
      el("p",values,"Die Verbindung dauert etwa 15 Sekunden. Während der Bedienung warten automatische Abfragen.");
      btn(nav,"Display öffnen",()=>this.start(),"primary");
      btn(nav,"Menü erkunden",()=>this.start(true));
      if (this.demand) {
        const a = this.demand.attributes;
        const box = el("section",card,undefined,"plans");
        const row = el("div",box,undefined,"row");
        const press = async action => {
          try {
            await this.ha.callWS({type:"systatouch/diagnosis",entry_id:a.diagnostic_entry,action});
          } catch {
            this.message="Diagnose nicht verfügbar";
            this.render();
          }
        };
        const status = {reading:"Lese Kessel …",closing:"Stelle Rolle wieder her …",
          busy:"Display belegt",failed:"Abfrage fehlgeschlagen",blocked:"Zugang prüfen"};
        const active = a.diagnostic_until;
        el("b",row,active ? "Kesseldiagnose · Hauptbedienteil" : "Kesseldiagnose");
        if (active) el("p",box,"Sitzungsende um "+new Date(active).toLocaleTimeString());
        if (a.sampled_at) el("p",box,"Zuletzt "+this.demand.state+" · "+new Date(a.sampled_at).toLocaleString());
        if (a.sampled_at && a.circuit_status && Number.isFinite(a.pump_phk))
          el("p",box,"Heizkreis: "+a.circuit_status+" · PHK-Ansteuerung: "+a.pump_phk+" %");
        if (status[a.read_status]) el("p",box,status[a.read_status]);
        if (!["reading","closing"].includes(a.read_status)) {
          if (!a.restore_required) btn(row,active?"Aktualisieren":"Diagnose starten",()=>press("read"));
          if (active || a.restore_required) btn(row,active?"Diagnose beenden":"Rolle wiederherstellen",()=>press("end"));
        }
      }
      this.discoveries(card,el);
      this.inventory(card,el);
      if (this.message) el("div",card,this.message,"status");
      this.programs(card,el);
    } else {
      if(this.exploring)root.querySelector(".eyebrow").textContent="COMPACT C · ERKUNDUNG";
      btn(foot,"Trennen",()=>this.stop());
      el("small",foot,"90 s ohne Eingabe · max. 5 min");
      if (this.mode !== "page") {
        title.textContent=this.requestedWeek?"Wochenprogramm wird gelesen …":this.mode==="starting"?"Verbinde mit Compact C …":"Lade Seite …";
      } else if(this.page.state==="explore"){
        this.explorer(this.page,card,title,values,nav,el,btn);
      } else {
        const page = this.page;
        title.textContent=page.title;
        this.tree(page,card,title,el);
        this.inventory(card,el);
        for (const [label,value] of Object.entries(page.values)) {
          const row = el("div",values,undefined,"row");
          el("span",row,label); el("strong",row,value);
        }
        for (const [id,label] of Object.entries(page.choices)) {
          btn(nav,label,()=>this.navigate(id),id==="5"?"primary":"");
        }
        el("div",card,"Reglerantwort · "+page.ms+" ms","status");
      }
    }
    if (this.diag && (this.mode==="page" || !this.active)) {
      const details=el("details",card);
      el("summary",details,"Seitendiagnose prüfen");
      el("div",details,"Positionen, Einheiten und Tasten. Keine Messwerte. Nur lokaler Download.");
      const json=JSON.stringify(this.diag,null,2);
      el("pre",details,json);
      btn(details,"JSON speichern",()=>{
        const a=document.createElement("a");
        a.href=URL.createObjectURL(new Blob([json],{type:"application/json"}));
        a.download="SystaTouch-Seite.json"; a.click();
        setTimeout(()=>URL.revokeObjectURL(a.href),1000);
      });
    }
  }
}
if (!customElements.get("systatouch-display")) customElements.define("systatouch-display",SystaTouchDisplay);
