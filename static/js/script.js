// UMess front end. All data comes from the Python API — no menu,
// ratings or credentials are hardcoded here.
const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
const DAYS=["Mon","Tue","Wed","Thu","Fri","Sat","Sun"];
let me=null, selectedDay=null, selectedStars=0;
const esc=t=>String(t??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
function showError(m){const e=$("#globalError");e.textContent=m;e.hidden=!m;if(m)e.scrollIntoView({behavior:"smooth",block:"center"});}
function showOk(m){const e=$("#globalOk");e.textContent=m;e.hidden=!m;if(m)setTimeout(()=>e.hidden=true,5000);}
let csrfToken=null;
async function ensureCsrf(){
  if(!csrfToken){const r=await fetch("/api/csrf");const d=await r.json().catch(()=>({}));csrfToken=d.csrf_token;}
  return csrfToken;
}
async function api(path,opts={}){
  const method=(opts.method||"GET").toUpperCase();
  const headers={"Content-Type":"application/json",...(opts.headers||{})};
  if(method!=="GET")headers["X-CSRF-Token"]=await ensureCsrf();
  let r=await fetch(path,{...opts,headers});
  let data=await r.json().catch(()=>({}));
  if(!r.ok&&r.status===403&&/CSRF/i.test(data.error||"")){
    csrfToken=null;headers["X-CSRF-Token"]=await ensureCsrf(); // token rotated (e.g. after logout)
    r=await fetch(path,{...opts,headers});data=await r.json().catch(()=>({}));
  }
  if(data.csrf_token)csrfToken=data.csrf_token;
  if(!r.ok) throw new Error(data.error||"Something went wrong. Please try again.");
  return data;
}
function showRecoveryCode(boxId,code,note){
  const box=$(boxId);if(!box||!code)return;
  box.hidden=false;
  box.innerHTML="<b>Your recovery code: "+esc(code)+"</b><br>"+esc(note||
    "Save this code somewhere safe. It is shown only once and is the only way to reset your password yourself.");
  box.scrollIntoView({behavior:"smooth",block:"center"});
}
const post=(path,data)=>api(path,{method:"POST",body:JSON.stringify(data)});
function formData(form){return Object.fromEntries(new FormData(form).entries());}
async function guard(fn){showError("");try{await fn();}catch(e){showError(e.message);}}

async function loadMe(){
  const d=await api("/api/me"); me=d.user; if(d.csrf_token)csrfToken=d.csrf_token;
  const badge=$("#unreadBadge"); badge.hidden=!d.unread; badge.textContent=d.unread;
  $("#authForms").hidden=!!me; $("#loggedInBox").hidden=!me;
  $("#managerPanel").hidden=!(me&&(me.role==="manager"||me.role==="admin"));
  $("#managerLoginForm").hidden=!!(me&&(me.role==="manager"||me.role==="admin"));
  $("#loginLink").textContent=me?("Hi, "+me.name):"Student Login";
  if(me){$("#loggedInText").textContent="Logged in as "+me.name+" ("+me.role+")."; loadProfile(); loadNotifications(); loadComplaints();}
  if(me&&(me.role==="manager"||me.role==="admin")) loadManager();
  loadMenu(); // re-render manager dish controls
}
async function loadProfile(){
  if(!me)return;
  const d=await api("/api/profile");
  $("#profileBox").innerHTML=
    "<p><b>My reviews:</b> "+d.my_reviews.length+" · <b>My complaints:</b> "+d.my_complaints.length+"</p>"+
    d.my_reviews.map(r=>`<p>★${r.stars} ${esc(r.dish)} — ${esc(r.text)} <span class="meta">(${esc(r.status)})</span></p>`).join("")+
    d.my_complaints.map(c=>`<p>Complaint: ${esc(c.category)} ${esc(c.dish)} — status: <b>${esc(c.status)}</b></p>`).join("");
}
async function loadSchedule(){
  const d=await api("/api/schedule");
  const meals=["Breakfast","Lunch","Snacks","Dinner"];
  $("#timingSets").innerHTML=["working","holiday"].map(dt=>
    `<p><b>${esc(d.timing_labels[dt])}</b><br>`+
    meals.map(m=>`${m}: ${esc(d.timings[dt][m].timing)}`).join(" · ")+"</p>").join("");
  const wk=d.timings.working;
  $("#cardTimings").textContent="Breakfast "+wk.Breakfast.timing+" · Dinner "+wk.Dinner.timing;
  if(d.menu_notes)$("#menuNotes").innerHTML=d.menu_notes.map(n=>`<li>${esc(n)}</li>`).join("");
  $("#scheduleGrid").innerHTML=DAYS.map(day=>`<article><b>${day}</b><br><span class="meta">Lunch:</span> ${esc(d.schedule[day].Lunch.join(", "))}<br><span class="meta">Dinner:</span> ${esc(d.schedule[day].Dinner.join(", "))}</article>`).join("");
}
async function loadMenu(){
  const q=encodeURIComponent($("#menuSearch").value||"");
  const meal=encodeURIComponent($("#mealFilter").value||"");
  const d=await api(`/api/menu?day=${selectedDay||""}&q=${q}&meal=${meal}`);
  selectedDay=d.day;
  $$("#dayTabs button").forEach(b=>b.setAttribute("aria-selected",b.dataset.day===d.day?"true":"false"));
  $("#messClock").textContent=(d.now_serving?("Now serving: "+d.now_serving):("Next meal: "+d.next_meal))+" · "+(d.timing_label||"");
  if(d.menu_notes)$("#menuNotes").innerHTML=d.menu_notes.map(n=>`<li>${esc(n)}</li>`).join("");
  let total=0; const dishNames=new Set();
  $("#menuList").innerHTML=Object.entries(d.menu).map(([meal,info])=>{
    total+=info.dishes.length; info.dishes.forEach(x=>dishNames.add(x.name));
    if(!info.dishes.length&&!info.cancelled&&!info.announcement)return "";
    return `<div class="meal"><h3>${meal} <span class="time">${esc(info.timing)}</span></h3>
      ${info.cancelled?'<p class="alert">⛔ This meal is cancelled.</p>':""}
      ${info.announcement?`<p class="ok">📢 ${esc(info.announcement)}</p>`:""}
      ${info.dishes.map(x=>`<div class="dish ${x.available?"":"unavailable"}"><b>${esc(x.name)}</b>
        ${x.available?"":'<span class="tag">Unavailable</span>'}
        <div>${x.allergens.map(a=>`<span class="tag ${a==="Vegetarian"?"ok":""}">${esc(a)}</span>`).join("")}</div>
        <div class="ing"><b>Ingredients:</b> ${esc(x.ingredients)}<br><b>Masalas:</b> ${esc(x.masalas)}</div>
        ${me&&(me.role==="manager"||me.role==="admin")?`<p>
          <button class="btn ghost small" data-edit="${x.id}" data-name="${esc(x.name)}" data-ing="${esc(x.ingredients)}" data-mas="${esc(x.masalas)}" data-av="${x.available?1:0}">Edit</button>
          <button class="btn ghost small" data-delete="${x.id}">Delete</button>
          <button class="btn ghost small" data-toggle="${x.id}" data-av="${x.available?0:1}">${x.available?"Mark unavailable":"Mark available"}</button></p>`:""}
        </div>`).join("")}</div>`;
  }).join("")||'<p class="muted">No dish matches your search.</p>';
  $("#statDishes").textContent=total; $("#cardDishes").textContent=total+" dishes";
  const sel=$("#dishSelect"); const cur=sel.value;
  if(dishNames.size) sel.innerHTML=[...dishNames].map(n=>`<option>${esc(n)}</option>`).join("");
  if(cur) sel.value=cur;
  const dl=$("#dishList"); if(dl&&dishNames.size) dl.innerHTML=[...dishNames].map(n=>`<option value="${esc(n)}">`).join("");
  $$("[data-delete]").forEach(b=>b.onclick=()=>guard(async()=>{
    if(!confirm("Delete this dish?"))return;
    await api("/api/manager/dishes/"+b.dataset.delete,{method:"DELETE"}); showOk("Dish deleted."); refreshAll();}));
  $$("[data-toggle]").forEach(b=>b.onclick=()=>guard(async()=>{
    await api("/api/manager/dishes/"+b.dataset.toggle,{method:"PUT",body:JSON.stringify({available:b.dataset.av})});
    showOk("Dish availability updated."); refreshAll();}));
  $$("[data-edit]").forEach(b=>b.onclick=()=>guard(async()=>{
    const name=prompt("Dish name",b.dataset.name); if(!name)return;
    const ingredients=prompt("Ingredients",b.dataset.ing); if(ingredients===null)return;
    const masalas=prompt("Masalas",b.dataset.mas); if(masalas===null)return;
    await api("/api/manager/dishes/"+b.dataset.edit,{method:"PUT",body:JSON.stringify({name,ingredients,masalas,available:b.dataset.av})});
    showOk("Dish updated."); refreshAll();}));
}
function boardHTML(rows){
  if(!rows.length)return '<p class="muted">No ratings yet.</p>';
  return rows.map((r,i)=>`<div class="bar-row"><span>${i+1}. <b>${esc(r.dish)}</b></span>
    <span class="bar" role="img" aria-label="${esc(r.dish)} rating ${r.rating} out of 5"><i style="width:${r.rating/5*100}%"></i></span>
    <span>${r.rating.toFixed(2)} ★ (${r.count})</span></div>`).join("");
}
async function loadLeaderboard(){
  const d=await api("/api/leaderboard");
  $("#leaderboard").innerHTML=boardHTML(d.leaderboard);
  $("#weeklyBoard").innerHTML=boardHTML(d.weekly);
  $("#cardFlagged").textContent=d.flagged.length+" flagged";
  $("#leaderNote").textContent=d.lowest?("Lowest rated: "+d.lowest.dish+" at "+d.lowest.rating.toFixed(2)+" ★ from "+d.lowest.count+" ratings. Badly reviewed dishes are flagged to mess management automatically."):"";
}
async function loadReviews(){
  const p=new URLSearchParams({sort:$("#reviewSort").value,meal:$("#reviewMeal").value,date:$("#reviewDate").value});
  const d=await api("/api/reviews?"+p);
  $("#statReviews").textContent=d.reviews.length; $("#cardReviews").textContent=d.reviews.length+" reviews";
  $("#reviewList").innerHTML=d.reviews.map(r=>`<article class="review">
    <b>${esc(r.author)}</b> <span class="meta">· ${esc(r.dish)} · ${esc(r.meal)} · ${"★".repeat(r.stars)}${"☆".repeat(5-r.stars)}
    · Hygiene ${r.hygiene||"-"}/5 · ${esc(new Date(r.created_at).toLocaleString())} · Status: ${esc(r.status)}${r.reported?" · ⚠ Reported":""}</span>
    <p>${esc(r.text)}</p>
    ${r.manager_response?`<p class="ok"><b>Mess management response:</b> ${esc(r.manager_response)}</p>`:""}
    <button class="btn ghost small" data-agree="${r.id}" ${r.agreed?"disabled":""}>👍 Agree (${r.likes})${r.agreed?" — you agreed":""}</button>
    <button class="btn ghost small" data-report="${r.id}">Report</button>
    ${r.mine?`<button class="btn ghost small" data-edit-review="${r.id}">Edit my review</button>
              <button class="btn ghost small" data-delete-review="${r.id}">Delete my review</button>`:""}
    ${me&&(me.role==="manager"||me.role==="admin")?`<button class="btn ghost small" data-respond="${r.id}">Respond as management</button>
              <button class="btn ghost small" data-delete-review="${r.id}">Hide (moderate)</button>`:""}
    </article>`).join("")||'<p class="muted">No reviews match.</p>';
  $$("[data-agree]").forEach(b=>b.onclick=()=>guard(async()=>{await post(`/api/reviews/${b.dataset.agree}/agree`,{});showOk("Thanks — your Agree was recorded.");refreshAll();}));
  $$("[data-report]").forEach(b=>b.onclick=()=>guard(async()=>{const d=await post(`/api/reviews/${b.dataset.report}/report`,{});showOk(d.message);loadReviews();}));
  $$("[data-delete-review]").forEach(b=>b.onclick=()=>guard(async()=>{
    if(!confirm("Delete / hide this review?"))return;
    await api("/api/reviews/"+b.dataset.deleteReview,{method:"DELETE"});showOk("Review removed.");refreshAll();}));
  $$("[data-edit-review]").forEach(b=>b.onclick=()=>guard(async()=>{
    const text=prompt("Edit your review"); if(!text)return;
    const stars=prompt("Stars 1–5","5"); if(!stars)return;
    await api("/api/reviews/"+b.dataset.editReview,{method:"PUT",body:JSON.stringify({text,stars})});
    showOk("Review updated.");refreshAll();}));
  $$("[data-respond]").forEach(b=>b.onclick=()=>guard(async()=>{
    const response=prompt("Management response"); if(!response)return;
    await post(`/api/reviews/${b.dataset.respond}/respond`,{response});showOk("Response posted.");refreshAll();}));
}
async function loadNotifications(){
  if(!me)return;
  const d=await api("/api/notifications");
  const badge=$("#unreadBadge");badge.hidden=!d.unread;badge.textContent=d.unread;
  $("#notifList").innerHTML=d.notifications.map(n=>`<div class="notif ${n.is_read?"":"unread"}">
    ${n.is_read?"":"<b>Unread:</b> "}${esc(n.text)}<br><span class="meta">${esc(new Date(n.created_at).toLocaleString())}</span></div>`).join("")
    ||'<p class="muted">No notifications yet.</p>';
}
async function loadComplaints(){
  if(!me)return;
  const d=await api("/api/complaints");
  const html=d.complaints.map(c=>`<p><b>${esc(c.category)}</b> ${esc(c.dish)} — ${esc(c.text)}
    · Status: <b>${esc(c.status)}</b> <span class="meta">${esc(new Date(c.created_at).toLocaleString())}</span>
    ${me&&(me.role==="manager"||me.role==="admin")?`<select data-complaint-status="${c.id}" aria-label="Complaint status">
      ${["open","in-progress","resolved"].map(s=>`<option ${s===c.status?"selected":""}>${s}</option>`).join("")}</select>`:""}</p>`).join("")
    ||'<p class="muted">No complaints yet.</p>';
  $("#complaintList").innerHTML="<h3>Complaints</h3>"+html;
  if($("#managerComplaints"))$("#managerComplaints").innerHTML=html;
  $$("[data-complaint-status]").forEach(sel=>sel.onchange=()=>guard(async()=>{
    await post(`/api/complaints/${sel.dataset.complaintStatus}/status`,{status:sel.value});
    showOk("Complaint status updated.");refreshAll();}));
}
async function loadSuggestions(){
  const d=await api("/api/suggestions");
  $("#suggestionList").innerHTML="<h3>Suggested dishes</h3>"+(d.suggestions.map(s=>
    `<p><b>${esc(s.dish)}</b> ${esc(s.reason)} — ${s.votes} votes
     <button class="btn ghost small" data-vote="${s.id}">Vote</button></p>`).join("")||'<p class="muted">No suggestions yet.</p>');
  $$("[data-vote]").forEach(b=>b.onclick=()=>guard(async()=>{await post(`/api/suggestions/${b.dataset.vote}/vote`,{});showOk("Vote recorded.");loadSuggestions();}));
}
async function loadAttendance(){
  const d=await api("/api/attendance");
  $("#attendanceCounts").textContent=d.attendance.length?
    "Planned attendance: "+d.attendance.map(a=>`${a.date} (${a.day}) ${a.meal}: ${a.count}`).join(" · "):"No attendance marked yet.";
}
async function loadManager(){
  const a=await api("/api/manager/analytics");
  $("#analyticsBox").innerHTML=`<h3>Analytics dashboard</h3><p>Average rating: <b>${a.avg_rating??"-"} ★</b> ·
    Reviews: <b>${a.review_count}</b> · Popular: <b>${a.popular?esc(a.popular.dish):"-"}</b> ·
    Lowest: <b>${a.lowest?esc(a.lowest.dish):"-"}</b><br>
    Complaints: ${esc(JSON.stringify(a.complaints))} · Waste reports: ${esc(JSON.stringify(a.waste))}<br>
    Attendance: ${a.attendance.map(x=>`${x.date} (${x.day}) ${x.meal}: ${x.count}`).join(" · ")||"none yet"}</p>`;
  const rep=await api("/api/manager/reported-reviews");
  $("#reportedList").innerHTML=rep.reviews.map(r=>`<p>⚠ ${esc(r.dish)} ★${r.stars} — ${esc(r.text)}
    <button class="btn ghost small" data-hide="${r.id}">Hide review</button></p>`).join("")||"No reported reviews.";
  $$("[data-hide]").forEach(b=>b.onclick=()=>guard(async()=>{
    await api("/api/reviews/"+b.dataset.hide,{method:"DELETE"});showOk("Review hidden.");refreshAll();}));
  const act=await api("/api/manager/activity");
  $("#activityList").innerHTML=act.activity.map(x=>`<p>${esc(new Date(x.created_at).toLocaleString())} — <b>${esc(x.actor)}</b>: ${esc(x.action)}</p>`).join("")||"No activity yet.";
  loadComplaints();
}
async function refreshAll(){await Promise.all([loadSchedule(),loadMenu(),loadLeaderboard(),loadReviews(),loadSuggestions(),loadAttendance()]);await loadMe();}

// star picker (reset after posting — fixes the old bug)
function renderStars(){
  $("#starPicker").innerHTML='<span class="stars">'+[1,2,3,4,5].map(n=>
   `<button type="button" role="radio" aria-checked="${n<=selectedStars}" aria-label="${n} stars" data-star="${n}">★</button>`).join("")+"</span>";
  $$("[data-star]").forEach(b=>b.onclick=()=>{selectedStars=+b.dataset.star;renderStars();});
}
function resetStars(){selectedStars=0;renderStars();}

// init tabs / selects
$("#dayTabs").innerHTML=DAYS.map(d=>`<button type="button" role="tab" aria-selected="false" data-day="${d}">${d}</button>`).join("");
$$("#dayTabs button").forEach(b=>b.onclick=()=>{selectedDay=b.dataset.day;guard(loadMenu);});
["mgrDay","statusDay"].forEach(id=>{$("#"+id).innerHTML=DAYS.map(d=>`<option>${d}</option>`).join("");});
(function(){const el=$("#attDate");if(!el)return;const fmt=d=>d.getFullYear()+"-"+String(d.getMonth()+1).padStart(2,"0")+"-"+String(d.getDate()).padStart(2,"0");
  const today=new Date(),max=new Date(Date.now()+7*864e5);
  el.value=fmt(today);el.min=fmt(today);el.max=fmt(max);})();
renderStars();

// forms
$("#registerForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  const d=await post("/api/register",formData(e.target));
  showOk("Registered and logged in.");e.target.reset();
  showRecoveryCode("#recoveryBox",d.recovery_code,d.recovery_note);refreshAll();});};
$("#loginForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/login",formData(e.target));showOk("Logged in.");e.target.reset();refreshAll();});};
$("#managerLoginForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  const d=await post("/api/login",formData(e.target));
  if(d.role!=="manager"&&d.role!=="admin")throw new Error("That is not a mess management account.");
  showOk("Logged in as mess management.");e.target.reset();refreshAll();});};
$("#resetForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  const d=await post("/api/reset-password",formData(e.target));
  showOk(d.message);e.target.reset();
  showRecoveryCode("#recoveryBox",d.recovery_code,
    "This is your NEW recovery code. Your old code no longer works. Save it somewhere safe — it is shown only once.");});};
const doLogout=()=>guard(async()=>{await post("/api/logout",{});me=null;showOk("Logged out.");refreshAll();});
$("#logoutBtn").onclick=doLogout; $("#managerLogoutBtn").onclick=doLogout;
$("#reviewForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  if(!selectedStars)throw new Error("Please choose a star rating.");
  const d=formData(e.target); d.stars=selectedStars;
  await post("/api/reviews",d); e.target.reset(); resetStars(); // rating reset after posting
  showOk("Review posted anonymously."); refreshAll();});};
$("#complaintForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/complaints",formData(e.target));showOk("Complaint submitted. Status: open.");e.target.reset();loadComplaints();loadProfile();});};
$("#wasteForm").onsubmit=e=>{e.preventDefault();guard(async()=>{const d=await post("/api/waste",formData(e.target));showOk(d.message);e.target.reset();});};
$("#attendanceForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/attendance",formData(e.target));showOk("Attendance marked.");loadAttendance();});};
$("#suggestionForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/suggestions",formData(e.target));showOk("Suggestion added.");e.target.reset();loadSuggestions();});};
$("#addDishForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/manager/dishes",formData(e.target));showOk("Dish added and students notified.");e.target.reset();refreshAll();});};
$("#timingForm").onsubmit=e=>{e.preventDefault();guard(async()=>{await post("/api/manager/timings",formData(e.target));showOk("Timing saved.");refreshAll();});};
$("#mealStatusForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  const d=formData(e.target); d.cancelled=e.target.cancelled.checked;
  await post("/api/manager/meal-status",d);showOk("Announcement published.");refreshAll();});};
$("#menuSearchBtn").onclick=()=>guard(loadMenu);
$("#reviewFilterBtn").onclick=()=>guard(loadReviews);
$("#markReadBtn").onclick=()=>guard(async()=>{await post("/api/notifications/read",{});loadNotifications();loadMe();});
$("#resetCodeForm").onsubmit=e=>{e.preventDefault();guard(async()=>{
  const d=await post("/api/manager/reset-code",formData(e.target));e.target.reset();
  showRecoveryCode("#managerRecoveryBox",d.recovery_code,
    "Give this code to student "+d.student_id+" in person. It replaces their old code and is shown only once.");});};
$("#backupBtn").onclick=()=>guard(async()=>{
  const d=await post("/api/manager/backup",{});showOk(d.message+" ("+d.backup+")");loadManager();});

guard(refreshAll);
setInterval(()=>{if(me)guard(async()=>{const d=await api("/api/me");
  const badge=$("#unreadBadge");badge.hidden=!d.unread;badge.textContent=d.unread;});},30000);
