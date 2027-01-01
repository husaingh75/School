(function(){
  var sb=document.getElementById("sidebar"), bd=document.getElementById("backdrop");
<<<<<<< HEAD
  var mobileToggle=document.getElementById("mobile-nav-toggle");
  var collapseToggle=document.getElementById("sidebar-collapse");
  try { if(localStorage.getItem("school-sidebar-collapsed")==="1" && window.innerWidth>=992) document.body.classList.add("sidebar-collapsed"); } catch(e) {}
  if(mobileToggle && sb) mobileToggle.addEventListener("click",function(){ sb.classList.toggle("show"); });
  if(collapseToggle) collapseToggle.addEventListener("click",function(){
    document.body.classList.toggle("sidebar-collapsed");
    var collapsed=document.body.classList.contains("sidebar-collapsed");
    collapseToggle.setAttribute("aria-label",collapsed?"Expand sidebar":"Collapse sidebar");
    collapseToggle.title=collapsed?"Expand sidebar":"Collapse sidebar";
    try { localStorage.setItem("school-sidebar-collapsed",collapsed?"1":"0"); } catch(e) {}
  });
=======
>>>>>>> fbd46d0b1ee3afc2e5beef0e46e44826b0d4de39
  function sync(){ if(bd) bd.classList.toggle("show", sb && sb.classList.contains("show") && window.innerWidth<992); }
  if(sb){
    new MutationObserver(sync).observe(sb,{attributes:true,attributeFilter:["class"]});
    sb.addEventListener("click",function(e){ if(e.target.closest("a")) sb.classList.remove("show"); });
    if(bd) bd.addEventListener("click",function(){ sb.classList.remove("show"); });
  }
  // auto-dismiss success/info alerts
  document.querySelectorAll(".alert-success,.alert-info").forEach(function(a){
    setTimeout(function(){ try{ bootstrap.Alert.getOrCreateInstance(a).close(); }catch(e){} },6000);
  });
  // prevent double submit + unsaved-changes warning on forms that post data
  var dirty=false, submitting=false;
  document.querySelectorAll("main form[method=post], main form[method=POST]").forEach(function(f){
    if(f.hasAttribute("data-no-guard")) return;
    f.addEventListener("input",function(){ dirty=true; });
    f.addEventListener("submit",function(){
      submitting=true;
      f.querySelectorAll("button:not([type=button]),input[type=submit]").forEach(function(b){
        setTimeout(function(){ b.classList.add("is-busy"); },0);
      });
    });
  });
  window.addEventListener("beforeunload",function(e){ if(dirty&&!submitting){ e.preventDefault(); e.returnValue=""; } });
  // shortcuts: "/" focuses search, Alt+N = new payment
  document.addEventListener("keydown",function(e){
    var t=e.target.tagName; if(/INPUT|TEXTAREA|SELECT/.test(t)||e.target.isContentEditable) return;
    if(e.key==="/"){ var s=document.getElementById("gsearch"); if(s){ e.preventDefault(); s.focus(); } }
    if(e.altKey && (e.key==="n"||e.key==="N")){ var a=document.querySelector("a[href$=\"/finance/receivables/new/\"]"); if(a){ e.preventDefault(); location.href=a.href; } }
  });
  // dark / light toggle (persisted per user via /theme/ and a cookie)
  var tb=document.getElementById("theme-toggle");
  function icon(){ if(tb) tb.innerHTML='<i class="bi bi-'+(document.documentElement.dataset.bsTheme==="dark"?"sun":"moon-stars")+'"></i>'; }
  icon();
  if(tb) tb.addEventListener("click",function(){
    var t=document.documentElement.dataset.bsTheme==="dark"?"light":"dark";
    document.documentElement.dataset.bsTheme=t; icon();
    var m=document.querySelector("[name=csrfmiddlewaretoken]"), fd=new FormData(); fd.append("theme",t);
    if(m) fd.append("csrfmiddlewaretoken",m.value);
    fetch(tb.dataset.url,{method:"POST",body:fd,credentials:"same-origin"});
  });
  // printing is always light & ink-friendly
  var prevTheme=null;
  window.addEventListener("beforeprint",function(){ prevTheme=document.documentElement.dataset.bsTheme; document.documentElement.dataset.bsTheme="light"; });
  window.addEventListener("afterprint",function(){ if(prevTheme) document.documentElement.dataset.bsTheme=prevTheme; });
  // ---- multi-select filter component (templates/core/_ms.html) ----
  document.querySelectorAll("[data-ms]").forEach(function(box){
    var text=box.querySelector(".ms-text"), badge=box.querySelector(".ms-count"), search=box.querySelector(".ms-search");
    var items=function(){ return Array.prototype.slice.call(box.querySelectorAll(".ms-item")); };
    function sync(){
      var on=items().filter(function(l){ return l.querySelector("input").checked; });
      text.textContent = on.length===0 ? box.dataset.all : on.length===1 ? on[0].textContent.trim() : on.length+" "+box.dataset.many;
      badge.textContent=on.length; badge.classList.toggle("d-none", on.length===0);
    }
    box.addEventListener("change", sync);
    search.addEventListener("input", function(){
      var q=search.value.trim().toLowerCase();
      items().forEach(function(l){ l.classList.toggle("d-none", q && l.textContent.toLowerCase().indexOf(q)<0); });
    });
    function setAll(v){ items().forEach(function(l){ if(!l.classList.contains("d-none")) l.querySelector("input").checked=v; }); sync(); }
    box.querySelector(".ms-all").addEventListener("click", function(){ setAll(true); });
    box.querySelector(".ms-none").addEventListener("click", function(){ setAll(false); });
    box.querySelector(".dropdown").addEventListener("shown.bs.dropdown", function(){ search.focus(); });
    // keyboard: arrows move between visible checkboxes, space toggles (native), Escape closes (Bootstrap)
    box.querySelector(".ms-menu").addEventListener("keydown", function(e){
      if(e.key!=="ArrowDown" && e.key!=="ArrowUp") return;
      e.preventDefault(); e.stopPropagation();
      var vis=items().filter(function(l){ return !l.classList.contains("d-none"); }).map(function(l){ return l.querySelector("input"); });
      var i=vis.indexOf(document.activeElement);
      var n = e.key==="ArrowDown" ? Math.min(i+1, vis.length-1) : (i<=0 ? -1 : i-1);
      if(n<0) search.focus(); else if(vis[n]) vis[n].focus();
    }, true);
  });
  // ---- table row selection helpers: [data-select-all] toggles every [data-row-check] in the same table ----
  document.querySelectorAll("[data-select-all]").forEach(function(all){
    var scope=all.closest("table")||document;
    all.addEventListener("change", function(){
      scope.querySelectorAll("[data-row-check]").forEach(function(c){ c.checked=all.checked; c.dispatchEvent(new Event("change",{bubbles:true})); });
    });
  });
  // ---- copy-to-clipboard buttons ----
  document.querySelectorAll("[data-copy]").forEach(function(b){
    b.addEventListener("click", function(){
      var src=document.querySelector(b.dataset.copy); if(!src) return;
      var v=src.value!==undefined ? src.value : src.textContent;
      (navigator.clipboard ? navigator.clipboard.writeText(v) : Promise.reject()).catch(function(){ src.select && src.select(); document.execCommand("copy"); });
      var old=b.innerHTML; b.innerHTML='<i class="bi bi-check2"></i> '+(b.dataset.done||"OK"); setTimeout(function(){ b.innerHTML=old; },1500);
    });
  });
  // ---- confirmation for destructive buttons: <button data-confirm="text"> ----
  document.querySelectorAll("[data-confirm]").forEach(function(b){
    b.addEventListener("click", function(e){ if(!confirm(b.dataset.confirm)){ e.preventDefault(); e.stopImmediatePropagation(); } });
  });
})();
